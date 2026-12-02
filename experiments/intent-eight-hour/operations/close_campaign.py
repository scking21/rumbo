"""Close the December 2 research draft using only remotely published evidence."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time

PROJECT = "scking21/rumbo"
REMOTE = f"https://github.com/{PROJECT}.git"
WEB = f"https://github.com/{PROJECT}"
BRANCH = "codex/intent-eight-hour-dec02"
PR = 86
PREFIX = "experiments/intent-eight-hour/"
DOCS = [PREFIX + "FINAL.md", PREFIX + "final/closure.json"]
LABELS = [f"{h}49" for h in range(10, 17)] + ["1750"]
CAMPAIGN = "rumbo-20261202-095357-175357"
FIRE = datetime.fromisoformat("2026-12-02T17:50:20+00:00").timestamp()
PARTIAL = datetime.fromisoformat("2026-12-02T17:53:29+00:00").timestamp()
DEADLINE = datetime.fromisoformat("2026-12-02T17:53:57+00:00").timestamp()
DISPLAY_CATEGORIES = ("whole_quote", "target_pointer", "target_absent", "other_content", "unreadable_return")
SHA = re.compile(r"^[0-9a-f]{40}$")


def utc(t=None):
    return datetime.fromtimestamp(time.time() if t is None else t, timezone.utc).isoformat()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def write(path, payload):
    out = path.with_suffix(path.suffix + ".pending")
    out.write_bytes(encode(payload))
    os.replace(out, path)


def call(args, *, data=None, cwd=None, env=None, deadline=DEADLINE, limit=14):
    remaining = min(limit, deadline - time.time() - .15)
    if remaining <= 0:
        raise TimeoutError("Command deadline reached")
    proc = subprocess.Popen([str(x) for x in args], stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env, start_new_session=True)
    try:
        output, errors = proc.communicate(data, timeout=remaining)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.communicate()
        raise TimeoutError(f"Timed out: {args[0]} {args[1]}")
    if proc.returncode:
        raise RuntimeError(f"{args[0]} {args[1]} exited {proc.returncode}: {errors.decode(errors='replace')[-360:]}")
    return output


def api(endpoint):
    return json.loads(call(["gh", "api", f"repos/{PROJECT}/{endpoint}"], limit=9))


def pages(endpoint, array):
    results = []
    page = 1
    while True:
        obj = api(endpoint + f"&page={page}")
        results.append(obj)
        if len(obj[array]) < 100 or 100*page >= obj["total_count"]:
            return results
        page += 1


def identity(p):
    need(p["number"] == PR and p["state"] == "open" and p.get("draft") is True, "PR 86 must be an open draft")
    for key, expected in (("head", BRANCH), ("base", "main")):
        part = p[key]
        need(part["repo"]["full_name"] == PROJECT and part["ref"] == expected and SHA.fullmatch(part["sha"]),
             f"Unexpected {key} repository, branch or SHA")
    return {"url": p["html_url"], "number": p["number"], "draft": p["draft"],
            "head": p["head"]["sha"], "main": p["base"]["sha"]}


def current_refs():
    with ThreadPoolExecutor(max_workers=2) as pool:
        pr = pool.submit(api, f"pulls/{PR}")
        main = pool.submit(api, "git/ref/heads/main")
        refs = identity(pr.result())
        actual_main = main.result()["object"]["sha"]
    need(refs["main"] == actual_main, "GitHub main and pull base observations disagree; retry")
    return refs


def ci_observation(sha, kind):
    if kind == "checks":
        items = pages(f"commits/{sha}/check-runs?per_page=100&filter=latest", "check_runs")
        runs = [r for p in items for r in p["check_runs"]]
        return [{k: r.get(k) for k in ("id", "name", "head_sha", "status", "conclusion",
                                         "started_at", "completed_at", "html_url")} for r in runs]
    items = pages(f"commits/{sha}/status?per_page=100", "statuses")
    return {"combined_state": items[0]["state"], "total_count": items[0]["total_count"], "contexts": [
        {k: s.get(k) for k in ("id", "context", "state", "description", "updated_at", "target_url")}
        for p in items for s in p["statuses"]]}


def observe_ci(refs, extra=()):
    distinct = sorted({refs["main"], refs["head"], *extra})
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {(sha, kind): pool.submit(ci_observation, sha, kind) for sha in distinct
                for kind in ("checks", "commit_status")}
        result = {sha: {} for sha in distinct}
        for (sha, kind), future in jobs.items():
            try:
                result[sha][kind] = future.result()
            except Exception as exc:
                result[sha][kind + "_error"] = str(exc)
    return {"observed_utc": utc(), "commits": result}


class Repo:
    def __init__(self, folder, index=None):
        self.folder = folder
        self.env = dict(os.environ)
        self.env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_INDEX_FILE": str(index)} if index else
                        {"GIT_TERMINAL_PROMPT": "0"})

    def git(self, *args, data=None, limit=12):
        return call(["git", "-C", self.folder, *args], data=data, env=self.env, limit=limit)

    def text(self, *args):
        return self.git(*args).decode().strip()

    def files(self, sha):
        return set(self.git("ls-tree", "-r", "-z", "--name-only", sha, "--", PREFIX).decode().split("\0")) - {""}

    def blob(self, sha, path):
        return self.git("show", f"{sha}:{path}")

    def remote(self):
        self.git("fetch", "--quiet", "--no-tags", REMOTE, f"refs/heads/{BRANCH}:refs/campaign/head", limit=22)
        return self.text("rev-parse", "refs/campaign/head")


def private_repo(checkout, state):
    target = state / "objects.git"
    if not (target / "HEAD").exists():
        call(["git", "init", "--bare", "--quiet", target])
        shared_objects = Path(call(["git", "-C", checkout, "rev-parse", "--path-format=absolute",
                                    "--git-path", "objects"]).decode().strip())
        (target / "objects/info/alternates").write_text(str(shared_objects) + "\n")
    repo = Repo(target, state / "private.index")
    for setting in ("user.name", "user.email"):
        value = call(["git", "-C", checkout, "config", "--get", setting]).decode().strip()
        need(bool(value), f"Missing repository identity {setting}")
        repo.git("config", "--local", setting, value)
    repo.git("config", "--local", "credential.helper", "!gh auth git-credential")
    return repo


def checked_receipt(receipt, label, observed=None):
    sha = receipt["commit"]
    need(SHA.fullmatch(sha) and receipt["head"] == sha, f"Invalid {label} publisher commit")
    expected = f"{WEB}/blob/{sha}/{PREFIX}hourly/{label}.json"
    need(receipt["url"] == expected, f"Wrong {label} publication URL")
    t = datetime.fromisoformat(receipt["verified_utc"].replace("Z", "+00:00"))
    earliest = datetime.fromisoformat(f"2026-12-02T{label[:2]}:{label[2:]}:00+00:00").timestamp()
    observed = time.time() if observed is None else observed
    need(t.tzinfo is not None and earliest <= t.timestamp() <= observed + 1, "Invalid receipt verification time")
    return sha


def study_report(path, raw):
    content = raw.decode()
    clean = re.sub(r"```.*?```", "", content, flags=re.S)
    title = next((line.lstrip("# ").strip() for line in clean.splitlines() if line.startswith("# ")), path)
    paragraphs = []
    for block in re.split(r"\n\s*\n", clean):
        if not block.strip() or block.lstrip().startswith(("#", "|", ">", "<", "-", "* ", "1.")):
            continue
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", " ".join(block.split()))
        text = re.sub(r"[\s·]+$", "", text)
        if text:
            paragraphs.append(text)
    measured = [s for s in paragraphs if re.search(r"\b\d+(?:[.,/]\d+)?", s) and
                re.search(r"correct|miss|accuracy|retriev|false|error|unsupported|scor|recover|exact|warn|warrant|interv|cases|requests", s, re.I)]
    take = measured[:2] if measured else paragraphs[:1]
    return {"path": path, "title": title, "sha256": hashlib.sha256(raw).hexdigest(),
            "excerpt_kind": "reported evidence" if measured else "published scope",
            "excerpts": take}


def collect(repo, head, scratch, allow_partial, observed=None):
    files = repo.files(head)
    receipts, rejected = [], []
    for label in reversed(LABELS):
        local = scratch / "branch-publisher" / (label + ".json")
        if not local.exists():
            continue
        try:
            receipt = json.loads(local.read_bytes())
            sha = checked_receipt(receipt, label, observed)
            repo.git("merge-base", "--is-ancestor", sha, head)
            rel = PREFIX + f"hourly/{label}.json"
            archived = repo.blob(sha, rel)
            need(rel in files and repo.blob(head, rel) == archived, f"Checkpoint changed since {label} readback")
            entry = json.loads(archived)
            need(entry["label_utc"] == label and entry["longitudinal_received"] == receipt["longitudinal"],
                 f"Publisher summary differs for {label}")
            receipts.append({"label": label, "verified": receipt, "snapshot": entry,
                             "sha256": hashlib.sha256(archived).hexdigest()})
        except Exception as exc:
            if not allow_partial:
                raise
            rejected.append({"label": label, "error": str(exc)})
    if not allow_partial:
        need(receipts and receipts[0]["label"] == "1750", "Final publisher receipt pending")
    newest = receipts[0] if receipts else None
    status = "verified 1750 publisher receipt" if newest and newest["label"] == "1750" else "partial checkpoint coverage"
    # A separately published workload may have a more recent audit than the last complete combined receipt.
    def most_recent(pattern):
        return max((p for p in files if re.fullmatch(re.escape(PREFIX) + pattern, p)), default=None)
    def artifact(path):
        if not path:
            return None
        data = repo.blob(head, path)
        return {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "data": json.loads(data)}
    pressure = artifact(most_recent(r"budget-pressure/checkpoints/\d{4}/audit\.json"))
    display_path = pressure["path"].rsplit("/", 1)[0] + "/display.json" if pressure else None
    display = artifact(display_path) if display_path in files else None
    if display:
        data = display["data"]
        need(set(data["by_arm_and_budget"]) == {"base", "candidate"}, "Missing corrected output arm")
        need(data["complete_pairs"] == pressure["data"]["complete_pairs"] and
             data["end_chain"] == pressure["data"]["chain"], "Corrected pressure display has a different receipt prefix")
        for counts in data["by_arm_and_budget"].values():
            observed = sum(bucket.get(k, 0) for bucket in counts.values() for k in DISPLAY_CATEGORIES)
            need(observed == data["complete_pairs"], "Corrected display count mismatch")
    history = artifact(most_recent(r"longitudinal/checkpoints/\d{4}/progress\.json"))
    final_audit = artifact(PREFIX+"longitudinal/checkpoints/1750/final/AUDIT.json") if PREFIX+"longitudinal/checkpoints/1750/final/AUDIT.json" in files else None
    if newest:
        snap = newest["snapshot"]
        expected = artifact(PREFIX+f"budget-pressure/checkpoints/{newest['label']}/audit.json")
        need(expected["data"] == snap["pressure"], "Snapshot and pressure audit disagree")
        if snap["longitudinal_received"]:
            expected = artifact(PREFIX+f"longitudinal/checkpoints/{newest['label']}/progress.json")
            need(expected["data"] == snap["longitudinal"], "Snapshot and longitudinal progress disagree")
    if pressure:
        d = pressure["data"]
        need(2*d["complete_pairs"] == d["actual_cli_calls"] and d["complete_pairs"] <= d["planned_pairs"],
             "Pressure denominator disagreement")
    if final_audit:
        d = final_audit["data"]
        need(history and d["closed_archive_replayed_cases"] == d["originals"] == history["data"]["originals"]
             and d["single_turn_deletions"] == history["data"]["deletions"], "Final history audit mismatch")
    paths = sorted(p for p in files if p.endswith("/README.md") or p.endswith("/REPORT.md") or
                   p == PREFIX + "longitudinal/checkpoints/1750/final/RESULTS.md")
    studies = [study_report(p, repo.blob(head, p)) for p in paths]
    return {"checkpoint_state": status,
            "pressure_reading": "Reported display categories come only from a corrected display.json on the same pair count and chain. Historical target_missing includes pointers and must not be read as absence.",
            "receipts": receipts, "rejected_receipts": rejected, "pressure": pressure, "pressure_display": display,
            "longitudinal": history, "longitudinal_final_audit": final_audit, "studies": studies}


def source(sha, path):
    return f"{WEB}/blob/{sha}/{path}"


def ci_text(observation, sha):
    item = observation["commits"][sha]
    facts = [f"{c['name']} = {c['status']}" + (f" ({c['conclusion']})" if c['conclusion'] else "")
             for c in item.get("checks", [])]
    status = item.get("commit_status", {})
    facts.extend(f"{s['context']} = {s['state']}" for s in status.get("contexts", []))
    facts.extend(f"{field} unavailable" for field in ("checks", "commit_status") if field+"_error" in item)
    return ", ".join(facts) if facts else "GitHub returned zero check runs and zero commit-status contexts"


def render(closure):
    head = closure["evidence_head"]
    ev = closure["evidence"]
    lines = ["# Eight-hour investigation closeout", "",
             f"Evidence observed at {closure['observed_utc']}. The final checkpoint state was **{ev['checkpoint_state']}**. "
             f"The branch contained {len(ev['studies'])} study, supporting or index reports. "
             f"[Evidence revision]({WEB}/commit/{head}) · [Machine-readable closure](final/closure.json)",
             "", "## Measured workloads", ""]
    if ev["pressure"]:
        item = ev["pressure"]; p = item["data"]
        lines.append(f"The pressure workload completed **{p['complete_pairs']:,}/{p['planned_pairs']:,} paired cells** "
                     f"and {p['actual_cli_calls']:,} real CLI calls. Child CPU totaled {p['cli_child_cpu_seconds']:,.2f} seconds "
                     f"and measured CLI wall time totaled {p['cli_wall_seconds']:,.2f} seconds. "
                     f"The first receipt was at {p['first_utc']} and the last was at {p['last_utc']}. "
                     f"[Published audit]({source(head, item['path'])})")
        display = ev["pressure_display"]
        if display:
            lines += ["", "| CLI and budget | Whole quotes | Target pointers | Target absent | Other content | Unreadable |",
                      "| --- | ---: | ---: | ---: | ---: | ---: |"]
            for arm, budgets in sorted(display["data"]["by_arm_and_budget"].items()):
                for budget, counts in sorted(budgets.items(), key=lambda v: int(v[0])):
                    cells = " | ".join(f"{counts.get(k, 0):,}" for k in DISPLAY_CATEGORIES)
                    lines.append(f"| {arm}, {budget} | {cells} |")
            lines += ["", f"Content categories come from the corrected display audit. "
                      f"[Visible output classification]({source(head,display['path'])})"]
        else:
            lines.extend(["", "The observed pressure prefix had no matching corrected display audit. "
                          "Whole-quote, pointer and absent counts are unavailable for this prefix."])
    else:
        lines.append("The observed branch contained no pressure audit.")
    if ev["longitudinal"]:
        item = ev["longitudinal"]; data = item["data"]; s = data["public_snapshot"]
        lines += ["", f"The synthetic dispatch workload evaluated **{data['originals']:,} original histories** "
                  f"and {data['deletions']:,} single-turn deletions. Recorded benchmark CPU totaled "
                  f"{s['benchmark_cpu_ns']/1e9:,.2f} seconds and benchmark wall time totaled "
                  f"{s['benchmark_wall_ns']/1e9:,.2f} seconds. Intentional idle wall time totaled "
                  f"{s['idle_wall_ns']/1e9:,.2f} seconds. [Published progress]({source(head, item['path'])})", "",
                  "| Unseen-phrasing model | Correct assertions | Correct reviews | Unsupported assertions | Wrong values | Other outcomes |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for model, counts in sorted(data["unseen_outcomes"].items()):
            keys = ("correct_assert", "correct_review", "unsupported_assert", "wrong_value")
            values = [counts.get(k, 0) for k in keys]
            lines.append("| " + " | ".join([model, *(f"{v:,}" for v in values),
                                            f"{sum(counts.values())-sum(values):,}"]) + " |")
        audit = ev["longitudinal_final_audit"]
        lines.extend(["", (f"The published final archive replay regenerated {audit['data']['closed_archive_replayed_cases']:,} histories. "
                           f"[Full replay audit]({source(head, audit['path'])})") if audit else
                      "The observed branch did not contain a final full-archive replay audit."])
    else:
        lines.extend(["", "The observed branch contained no longitudinal progress export."])
    lines += ["", "## Published study evidence", ""]
    for s in ev["studies"]:
        lines += [f"### {s['title']}", ""]
        excerpts = s["excerpts"]
        lines.append(" ".join(excerpts) + f" [Published report]({source(head,s['path'])})")
        lines.append("")
    lines += ["## GitHub readback", "",
              f"Main at the recorded observation was [{closure['main'][:12]}]({WEB}/commit/{closure['main']}). "
              f"{ci_text(closure['ci'], closure['main'])}.", "",
              f"The source head was [{head[:12]}]({WEB}/commit/{head}). {ci_text(closure['ci'],head)}. "
              f"These observations precede the commit adding this report. The closing owner also records the "
              f"resulting head and its CI readback in the publication receipt. [Draft pull request]({WEB}/pull/{PR})"]
    return ("\n".join(lines)+"\n").encode()


def freeze_commit(repo, head, closure):
    paths = repo.files(head)
    need(not any(p in paths for p in DOCS), "Existing closeout must be recovered from the remote")
    repo.git("read-tree", head)
    for path, content in zip(DOCS, (render(closure), encode(closure))):
        blob = repo.git("hash-object", "-w", "--stdin", data=content).decode().strip()
        repo.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}")
    tree = repo.text("write-tree")
    staged = repo.text("diff-tree", "-r", "--no-commit-id", "--name-only", head, tree).splitlines()
    need(set(staged) == set(DOCS), "Refusing to publish a change outside the two closeout documents")
    return repo.git("commit-tree", tree, "-p", head, "-m", "Close the measured eight-hour intent investigation").decode().strip()


def verify_existing(repo, head):
    closure = json.loads(repo.blob(head, DOCS[1]))
    need(closure["campaign"] == CAMPAIGN and repo.blob(head, DOCS[0]) == render(closure), "Unexpected existing final documents")
    closed = repo.text("log", "-1", "--format=%H", head, "--", DOCS[1])
    need(repo.text("rev-parse", closed+"^") == closure["evidence_head"], "Closure provenance mismatch")
    need(set(repo.text("diff-tree","--no-commit-id","-r","--name-only",closed).splitlines()) == set(DOCS),
         "Closure commit scope mismatch")
    return closed, closure


def publisher_finished(scratch):
    path = scratch / "branch-publisher" / "owner.lock"
    if not path.exists():
        return True
    with path.open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False


def publish(repo, scratch, state):
    refs = current_refs()
    head = repo.remote()
    need(refs["head"] == head, "Verified PR head and fetched branch differ")
    files = repo.files(head)
    if not any(p in files for p in DOCS):
        evidence = collect(repo, head, scratch, time.time() >= PARTIAL)
        ci = observe_ci(refs)
        closure = {"schema": 1, "campaign": CAMPAIGN, "observed_utc": utc(), "draft": refs,
                   "evidence_head": head, "main": refs["main"], "ci": ci, "evidence": evidence}
        write(state / "observed.json", closure)
        need(time.time() < DEADLINE-11, "Insufficient time to publish and verify")
        with (scratch / "publish.lock").open("a") as coordination:
            fcntl.flock(coordination, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if evidence["checkpoint_state"] != "verified 1750 publisher receipt":
                need(publisher_finished(scratch), "Regular publisher is still active; do not preempt final checkpoint")
            need(current_refs()["head"] == head, "Research draft advanced before push")
            closed = freeze_commit(repo, head, closure)
            need(time.time() < DEADLINE-10, "Insufficient final readback budget before push")
            repo.git("push", "--porcelain", REMOTE, f"{closed}:refs/heads/{BRANCH}", limit=7)
    # Let other regular publishers proceed while GitHub allocates check runs.
    after = current_refs()
    verified_head = repo.remote()
    need(verified_head == after["head"], "Post-publication PR and branch heads disagree")
    closed, closure = verify_existing(repo, verified_head)
    post_ci = observe_ci(after, [closed])
    result = {"state": "published and verified", "verified_utc": utc(), "commit": closed,
              "observed_pr_head": verified_head, "main": after["main"], "pull_request": after["url"],
              "checkpoint_state": closure["evidence"]["checkpoint_state"], "ci": post_ci,
              "ci_observation_complete": all("checks" in v and "commit_status" in v for v in post_ci["commits"].values()),
              "final_url": source(closed, DOCS[0]), "closure_url": source(closed, DOCS[1])}
    need(time.time() < DEADLINE, "Remote verification crossed the campaign deadline")
    write(state / "receipt.json", result)
    return result


def closing_readback(state, closed):
    while time.time() < DEADLINE-17:
        time.sleep(min(30, max(0, DEADLINE-17-time.time())))
    if time.time() >= DEADLINE-2:
        return
    try:
        refs = current_refs()
        ci = observe_ci(refs, [closed])
        latest = {"observed_utc": utc(), "refs": refs, "ci": ci}
    except Exception as exc:
        latest = {"observed_utc": utc(), "error": str(exc)}
    if time.time() < DEADLINE:
        write(state / "latest-ci.json", latest)


def local_partial(repo, scratch, state, seen_early):
    # Keep an actual evidence record if GitHub cannot be read during the final seconds.
    # Source identity here is the publisher's own earlier readback, not a fresh remote verification.
    for label in reversed(LABELS):
        path = scratch / "branch-publisher" / (label + ".json")
        if not path.exists():
            continue
        try:
            receipt = json.loads(path.read_bytes())
            head = checked_receipt(receipt, label)
            ev = collect(repo, head, scratch, True)
            write(state / "local-evidence.json", {"state": "publisher-verified source; current GitHub state unavailable",
                  "observed_utc": utc(), "head": head, "source_receipt": receipt, "evidence": ev})
            return
        except Exception:
            continue
    if seen_early:
        write(state / "local-evidence.json", {"state": "no verified combined receipt available locally",
              "observed_utc": utc(), "armed_remote_head": seen_early})


def run(checkout, scratch):
    state = scratch / "closeout"
    state.mkdir(parents=True, exist_ok=True)
    with (state / "owner.lock").open("a") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if time.time() >= DEADLINE:
            return
        repo = private_repo(checkout, state)
        try:
            warmed = repo.remote()
        except Exception as exc:
            warmed = None
            write(state / "warmup-error.json", {"observed_utc": utc(), "error": str(exc)})
        write(state / "armed.json", {"pid": os.getpid(), "armed_utc": utc(), "deadline_utc": utc(DEADLINE),
                                    "armed_remote_head": warmed, "account_target": PROJECT, "branch": BRANCH, "pr": PR,
                                    "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()})
        while time.time() < FIRE:
            time.sleep(min(40, max(0, FIRE-time.time())))
        captured_fallback = False
        while time.time() < DEADLINE-2:
            if not captured_fallback and time.time() >= PARTIAL-16 and time.time() < PARTIAL and not (scratch / "branch-publisher/1750.json").exists():
                local_partial(repo, scratch, state, warmed)
                captured_fallback = True
            ready = (scratch / "branch-publisher/1750.json").exists()
            existing = (state / "receipt.json").exists()
            if ready or existing or (time.time() >= PARTIAL and publisher_finished(scratch)):
                try:
                    result = publish(repo, scratch, state)
                    print(json.dumps(result), flush=True)
                    closing_readback(state, result["commit"])
                    return
                except Exception as exc:
                    if time.time() >= DEADLINE:
                        return
                    write(state / "attempt.json", {"utc": utc(), "error": repr(exc), "final_receipt_present": ready})
            time.sleep(min(1.4, max(0, DEADLINE-2-time.time())))
        if time.time() < DEADLINE:
            write(state / "partial.json", {"state": "publication unverified at cutoff", "observed_utc": utc(),
                "latest_error": json.loads((state / "attempt.json").read_text()) if (state / "attempt.json").exists() else None,
                "publisher_receipt_files_present": sorted(p.name for p in (scratch/"branch-publisher").glob("*.json"))})


def rehearse_fixtures(state):
    head = "b"*40
    slot = PREFIX + "hourly/1750.json"
    pressure = {"actual_cli_calls": 8, "complete_pairs": 4, "planned_pairs": 5, "chain": "fixture",
                "cli_child_cpu_seconds": 1, "cli_wall_seconds": 2, "first_utc": "fixture", "last_utc": "fixture"}
    display = {"complete_pairs": 4, "end_chain": "fixture", "by_arm_and_budget": {
        arm: {"200":{"target_pointer": 2,"first_visible_pointer_is_target": 2},
              "400":{"whole_quote": 1}, "800":{"target_absent": 1}} for arm in ("base","candidate")}}
    progress = {"originals": 4, "deletions": 9, "public_snapshot": {
        "benchmark_cpu_ns": 3, "benchmark_wall_ns": 4, "idle_wall_ns": 5},
        "unseen_outcomes": {"fixture":{"correct_assert": 2, "correct_review": 1, "wrong_value": 1}}}
    data = {slot: {"label_utc": "1750", "longitudinal_received": True, "pressure": pressure, "longitudinal": progress},
            PREFIX+"budget-pressure/checkpoints/1750/audit.json": pressure,
            PREFIX+"budget-pressure/checkpoints/1750/display.json": display,
            PREFIX+"longitudinal/checkpoints/1750/progress.json": progress,
            PREFIX+"longitudinal/checkpoints/1750/final/AUDIT.json": {
                "closed_archive_replayed_cases":4, "originals":4, "single_turn_deletions":9}}
    class Fixture:
        def files(self, sha):
            return set(data)
        def blob(self, sha, path):
            return encode(data[path])
        def git(self, *args):
            need(args == ("merge-base","--is-ancestor",head,head), "Unexpected fixture ancestry")

    with tempfile.TemporaryDirectory(dir=state) as tmp:
        src = Path(tmp)
        folder = src / "branch-publisher"
        folder.mkdir()
        rec = {"commit": head, "head": head, "longitudinal": True, "verified_utc": utc(FIRE+20),
               "url": source(head, slot)}
        write(folder/"1750.json", rec)
        ev = collect(Fixture(), head, src, False, FIRE+30)
        need(ev["longitudinal"]["data"]["originals"] == 4 and ev["pressure_display"]["data"] == display,
             "Combined fixture failed")
        facts = {"evidence_head":head, "main":head,"ci":{"commits":{head:{"checks":[],"commit_status":{}}}},
                 "evidence":ev,"observed_utc":"fixture"}
        output = render(facts)
        need(b"| base, 200 | 0 | 2 | 0 | 0 | 0 |" in output and b"4 original histories" in output,
             "Corrected pressure and history rendering failed")
        write(folder/"1750.json", {**rec, "head": "0"*40})
        corrupt = collect(Fixture(), head, src, True, FIRE+30)
        need(not corrupt["receipts"] and len(corrupt["rejected_receipts"]) == 1, "Bad receipt falsely verified")
        display["end_chain"] = "broken"
        try:
            collect(Fixture(), head, src, True, FIRE+30)
        except ValueError as exc:
            need("different receipt prefix" in str(exc), "Wrong corrected-display error")
        else:
            raise ValueError("Corrupt corrected-display fixture accepted")
    return ["matching 1750 receipt", "corrected whole/pointer/absent conservation", "synthetic replay denominators",
            "mismatched receipt downgraded", "mismatched display chain rejected"]


def rehearse(checkout, scratch):
    state = scratch / "closeout"
    state.mkdir(parents=True, exist_ok=True)
    repo = Repo(checkout)
    refs = current_refs()
    h = refs["head"]
    # Read only published Git objects, even if the local worktree has unpublished research.
    evidence = collect(repo, h, scratch, True)
    need(evidence["studies"] and evidence["pressure"], "Expected published pilot evidence")
    ci = observe_ci(refs)
    closure = {"schema": 1, "campaign": CAMPAIGN, "observed_utc": utc(), "draft": refs,
               "evidence_head": h, "main": refs["main"], "ci": ci, "evidence": evidence}
    need(all("checks" in v and "commit_status" in v for v in ci["commits"].values()), "Rehearsal CI query failed")
    preview = render(closure)
    need(b"paired cells" in preview and len(preview) > 400, "Workload rendering failed")
    try:
        identity({**{"number": 86, "state": "closed", "draft": True}})
    except ValueError:
        pass
    else:
        raise ValueError("Closed-PR guard failed")
    need(not (set(DOCS) & repo.files(h)), "Unexpected closeout documents before close")
    early_guard = False
    try:
        collect(repo, h, scratch, False)
    except ValueError as exc:
        early_guard = str(exc) == "Final publisher receipt pending"
    need(early_guard, "Missing-1750 guard failed")
    fixture_checks = rehearse_fixtures(state)
    with tempfile.TemporaryDirectory(dir=state) as tmp:
        test_dir = Path(tmp)
        test_repo = private_repo(checkout, test_dir)
        remote = test_repo.remote()
        need(SHA.fullmatch(remote), "Private fetch failed")
        test_repo.git("read-tree", remote)
        need(test_repo.text("write-tree") == test_repo.text("rev-parse", remote+"^{tree}"), "Private index mismatch")
        folder = test_dir / "branch-publisher"
        folder.mkdir()
        with (folder/"owner.lock").open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            need(not publisher_finished(test_dir), "Active publisher owner not detected")
        need(publisher_finished(test_dir), "Released publisher owner still active")
        fixture_checks += ["fresh private fetch and unchanged private index", "active and released regular owner locks"]
    result = {"state": "read-only rehearsal", "temporary_fixture_checks": fixture_checks, "observed_utc": utc(), "source": refs, "ci": ci,
              "reports_read": len(evidence["studies"]), "pilot_pairs": evidence["pressure"]["data"]["complete_pairs"],
              "no_final_documents_written": True, "no_git_commits_created": True, "early_receipt_guard": early_guard,
              "in_memory_preview_bytes": len(preview)}
    write(state / "rehearsal.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("rehearse", "arm"))
    parser.add_argument("--checkout", type=Path, default=Path("/workspace/rumbo-eight-hour"))
    parser.add_argument("--scratch", type=Path, default=Path("/workspace/scratch/rumbo-eight-hour"))
    args = parser.parse_args()
    if args.mode == "arm":
        run(args.checkout.resolve(), args.scratch.resolve())
    else:
        rehearse(args.checkout.resolve(), args.scratch.resolve())
