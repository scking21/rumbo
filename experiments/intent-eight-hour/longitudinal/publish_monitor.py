"""Bounded PR #86 publication monitor. Run the deployed copy from its scratch directory."""
import argparse
import fcntl
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time

REPO = "scking21/rumbo"
PR = "86"
BRANCH = "codex/intent-eight-hour-dec02"
END = "2026-12-02T17:53:45Z"


class NeedsConnector(RuntimeError):
    pass


def github(args):
    proc = subprocess.run(["gh", *args], check=False, capture_output=True, text=True, timeout=35)
    if proc.returncode:
        # Never retain ambient environment or credential information in the audit.
        reason = next((status for status in ("HTTP 401", "HTTP 403", "HTTP 404", "HTTP 429", "HTTP 502", "HTTP 503")
                       if status in proc.stderr), "unclassified")
        explanation = proc.stderr.lower()
        permanent_forbidden = "HTTP 403" in proc.stderr and not any(
            token in explanation for token in ("rate limit", "retry after", "temporarily", "secondary limit"))
        permanent = permanent_forbidden or "HTTP 401" in proc.stderr or "HTTP 404" in proc.stderr or any(
            phrase in explanation for phrase in ("resource not accessible", "requires authentication", "forbidden by"))
        error_type = NeedsConnector if permanent else RuntimeError
        raise error_type(f"gh {args[0]} failed with exit code {proc.returncode} ({reason})")
    return proc.stdout.strip()


def target():
    meta = json.loads(github(["pr", "view", PR, "--repo", REPO, "--json", "number,headRefName,state,url"]))
    if meta["number"] != int(PR) or meta["headRefName"] != BRANCH or meta["state"] != "OPEN":
        raise NeedsConnector("scheduled target is no longer the open branch PR")
    return meta


def marker(label):
    return f"<!-- rumbo-eight-hour-longitudinal-20261202-{label} -->"


def posted(label):
    # --jq streams each selected record separately, including successive API result pages.
    expr = ('.[] | select(.user.login == "scking21" and (.body | contains("' + marker(label) +
            '"))) | .html_url')
    output = github(["api", "--paginate", "repos/" + REPO + "/issues/" + PR + "/comments?per_page=100",
                     "--jq", expr]).splitlines()
    if len(output) > 1:
        raise ValueError("multiple remote comments for checkpoint marker")
    return output[0] if output else None


def display(value):
    return "review" if value is None else ", ".join(value)


def body(label, path, ck, ev, run):
    progress = run.read(path / "progress.json")
    manifest = run.read(path / "manifest.json")
    sample = run.read(path / "example.json")
    snap = progress["public_snapshot"]
    model = progress["unseen_outcomes"]["anchored_replay"]
    cpu, wall, idle = [snap[k] / run.NS for k in ("benchmark_cpu_ns", "benchmark_wall_ns", "idle_wall_ns")]
    gap1, gap2 = [snap[k] / run.NS for k in ("unobserved_before_last_ns", "unobserved_after_last_ns")]
    assert_wrong = model["wrong_value"] + model["unsupported_assert"]
    prefix = "experiments/intent-eight-hour/longitudinal/checkpoints/" + label
    lines = [f"### Dispatch-history checkpoint, {label[:2]}:{label[2:]} UTC", "",
             f"Coverage from 09:53:57 UTC through {manifest['data_through']}. The receipt chain contains "
             f"{snap['batches']:,} completed batches, {progress['originals']:,} original conversations and "
             f"{progress['deletions']:,} single-turn deletions.", "",
             f"Measured benchmark CPU was **{cpu:,.3f} s** across **{wall:,.3f} s** of elapsed batch time. "
             f"The journal recorded {idle:,.3f} s of intentional idle, {gap1:,.3f} s before or between committed "
             f"receipts, {gap2:,.3f} s after the last completed receipt at cutoff, and "
             f"{snap['discarded_wall_ns']/run.NS:,.3f} s of discarded batch time.", "",
             f"With its wording register withheld, anchored replay made {model['correct_assert']:,} correct assertions, "
             f"{model['correct_review']:,} correct reviews, **{assert_wrong:,} wrong assertions** "
             f"({model['unsupported_assert']:,} unsupported and {model['wrong_value']:,} wrong tuples), and "
             f"**{model['needless_review']:,} needless reviews**.", "",
             f"The disjoint increment covers seeds [{manifest['seed_interval'][0]:,}, "
             f"{manifest['seed_interval'][1]:,}). Independent replay matched prediction/gold digests, "
             f"sample digests and every aggregate for all {manifest['increment_replayed_cases']:,} originals in this increment."]
    if sample:
        guess = sample["decisions"]["unseen/anchored_replay"]
        label_text = ev.b.outcome(sample["gold"], guess).replace("_", " ")
        lines += ["", f"The preselected witness at seed {sample['seed']:,} is a **{label_text}**. Gold was "
                  f"“{display(sample['gold'])}” and anchored replay returned “{display(guess)}”."]
    lines += ["", f"Receipt head SHA-256 `{snap['head_sha256']}`. Checkpoint manifest SHA-256 "
              f"`{ev.sha_file(path / 'manifest.json')}`. The portable increment, witness and cumulative progress "
              f"are prepared under `{prefix}/`.", ""]
    final_file = path / "final" / "AUDIT.json"
    if label == ck.FINAL and final_file.exists():
        audit = run.read(final_file)
        lines += [f"The full closed archive regenerated all {audit['closed_archive_replayed_cases']:,} original "
                  f"conversations and their deletion predictions. The standalone results and audit are under "
                  f"`{prefix}/final/`.", ""]
    lines.append(marker(label))
    return "\n".join(lines) + "\n"


def free_lock(path):
    with path.open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


def append_log(path, message):
    with path.open("a") as out:
        out.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + message + "\n")
        out.flush()


def monitor(source, state, preflight=False):
    sys.path.insert(0, str(source))
    import checkpoint as ck
    import evidence as ev
    import runner as run
    data = state / "journal"
    controls = state / "publication"
    controls.mkdir(parents=True, exist_ok=True)
    outbox = controls / "outbox"
    outbox.mkdir(exist_ok=True)
    output = source / "checkpoints"
    config = run.read(data / "config.json")
    if config["source_sha256"] != run.sources():
        raise ValueError("worker source hashes differ")
    if preflight:
        print(json.dumps({"target": target(), "markers_already_posted": {ck.LABELS[0]: posted(ck.LABELS[0])},
                          "outputs": str(output), "config": run.digest(config)}))
        return

    endpoint = run.instant(END)
    if time.time_ns() >= endpoint:
        raise ValueError("publication window is closed")
    with (controls / "publisher.lock").open("a+") as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        pathlog = controls / "monitor.log"
        # Enforce the wall-clock ceiling even during network requests or delayed catch-up replay.
        def expire(signum, frame):
            raise SystemExit("publication monitor reached its hard UTC deadline")
        signal.signal(signal.SIGALRM, expire)
        signal.setitimer(signal.ITIMER_REAL, max(.01, (endpoint-time.time_ns())/run.NS))
        append_log(pathlog, f"acquired publisher lock, pid {os.getpid()}")
        package_process = None
        next_health = 0
        done = set()
        next_delivery_attempt = {}
        while time.time_ns() < endpoint:
            try:
                now = time.time_ns()
                if now >= next_health and not (data / "final.json").exists():
                    try:
                        with run.owner(data):
                            inactive = True
                    except ValueError:
                        inactive = False
                    if inactive:
                        args = [sys.executable, "-B", str(source/"runner.py")]
                        if now >= config["deadline_ns"]:
                            subprocess.run(args+["close", "--data", str(data)], check=True, stdout=subprocess.DEVNULL)
                        else:
                            with (controls/"worker-recovery.log").open("ab") as log:
                                subprocess.Popen(args+["run", "--data", str(data), "--batch-size", str(config["batch_size"]),
                                                 "--period-seconds", str(config["period_s"]), "--duty", str(config["duty"])],
                                                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                                 start_new_session=True)
                        append_log(pathlog, "worker journal lock was free, invoked bounded recovery")
                    next_health = now + 45*run.NS
                closed = (data / "final.json").exists()
                final_stage = controls / "closed-archive"
                final_dest = output / ck.FINAL / "final"
                if closed and not (final_dest / "AUDIT.json").exists():
                    if final_stage.exists() and (final_stage / "AUDIT.json").exists() and final_dest.parent.exists():
                        os.rename(final_stage, final_dest)
                        append_log(pathlog, "full closed archive and verified report ready")
                    elif (not (final_stage / "AUDIT.json").exists()
                          and (package_process is None or package_process.poll() is not None)
                          and free_lock(controls / "closed-replay.lock")):
                        with (controls / "closed-replay.log").open("ab") as log:
                            package_process = subprocess.Popen(["flock", "-n", str(controls/"closed-replay.lock"),
                                    sys.executable, "-B", str(source/"evidence.py"),
                                    "package", "--data", str(data), "--out", str(final_stage)], stdout=log,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
                        append_log(pathlog, f"started independent closed-archive replay, pid {package_process.pid}")
                wake = min(next_health, endpoint, now + 45*run.NS) if not closed else now + 1*run.NS
                # Preparation is independent of account and network availability.
                for label in ck.LABELS:
                    path = output / label
                    if now < ck.cutoff(label):
                        wake = min(wake, ck.cutoff(label))
                        break
                    if label == ck.FINAL and not closed:
                        wake = min(wake, now + run.NS)
                        break
                    if not (path / "manifest.json").exists():
                        ck.export(data, output, label)
                        checked = ck.verify(output, None, through=label)
                        ev.atomic_bytes(controls / f"{label}.ready.json", run.encoded(checked)+b"\n")
                        append_log(pathlog, f"verified {label} increment through {checked['originals']} originals")
                for label in ck.LABELS:
                    if label in done:
                        continue
                    posted_file = outbox / f"{label}.posted.json"
                    repair_file = outbox / f"{label}.repair.json"
                    if posted_file.exists() or repair_file.exists():
                        done.add(label)
                        continue
                    now = time.time_ns()
                    due = max(ck.schedule(label), next_delivery_attempt.get(label, 0))
                    if now < due:
                        wake = min(wake, due)
                        continue
                    if now >= endpoint:
                        break
                    path = output / label
                    if not (path / "manifest.json").exists():
                        continue
                    text_file = outbox / f"{label}.md"
                    if not text_file.exists():
                        ev.atomic_bytes(text_file, body(label, path, ck, ev, run).encode())
                    base = {"marker": marker(label), "body_sha256": ev.sha_file(text_file),
                            "pr": "https://github.com/scking21/rumbo/pull/86", "body_file": str(text_file),
                            "manifest_sha256": ev.sha_file(path/"manifest.json")}
                    disabled = controls / "cli-auth-unavailable.json"
                    try:
                        if disabled.exists():
                            raise NeedsConnector(run.read(disabled)["reason"])
                        url = posted(label)
                        if not url:
                            target()
                            if time.time_ns() >= endpoint:
                                break
                            github(["pr", "comment", PR, "--repo", REPO, "--body-file", str(text_file)])
                            url = posted(label)
                            if not url:
                                raise RuntimeError("remote marker not yet observed")
                        remote = {**base, "url": url, "observed_utc": run.iso(time.time_ns())}
                        ev.atomic_bytes(posted_file, run.encoded(remote) + b"\n")
                        append_log(pathlog, f"verified remote comment {label} {url}")
                        done.add(label)
                    except NeedsConnector as err:
                        status = {**base, "delivery": "NEEDS_CONNECTOR", "reason": str(err),
                                  "observed_utc": run.iso(time.time_ns())}
                        ev.atomic_bytes(repair_file, run.encoded(status) + b"\n")
                        if not disabled.exists():
                            ev.atomic_bytes(disabled, run.encoded({"reason": str(err)}) + b"\n")
                        append_log(pathlog, f"handed comment {label} to reporting owner via {repair_file}")
                        done.add(label)
                    except (RuntimeError, subprocess.TimeoutExpired) as transient:
                        next_delivery_attempt[label] = time.time_ns() + 25*run.NS
                        wake = min(wake, next_delivery_attempt[label])
                        append_log(pathlog, f"transient comment error for {label}: {transient}")
                if len(done) == len(ck.LABELS) and (final_dest/"AUDIT.json").exists():
                    append_log(pathlog, "all checkpoint archives verified and each comment posted or handed off")
                    return
                time.sleep(max(.15, min(45, (wake-time.time_ns())/run.NS)))
            except Exception as err:
                append_log(pathlog, f"recoverable error: {type(err).__name__}: {err}")
                time.sleep(min(15, max(0, (endpoint-time.time_ns()) / run.NS)))
        raise RuntimeError("bounded publisher stopped at hard cutoff with outstanding artifacts or comments")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", required=True, type=Path)
    p.add_argument("--state", required=True, type=Path)
    p.add_argument("--preflight", action="store_true")
    args = p.parse_args()
    monitor(args.source.resolve(), args.state.resolve(), args.preflight)


if __name__ == "__main__":
    main()
