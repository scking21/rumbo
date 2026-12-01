#!/usr/bin/env python3
"""Exercise compact decision summaries with reproducible, synthetic records.

Each case calls the selected Python CLI for a full view and a character-limited
view of the same file. One in eight generated histories has 25 to 80 topics. A case can be replayed by itself using its reported seed.
No API credentials or model calls are involved.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shlex
import subprocess
import sys
import tempfile


CLI = Path(__file__).resolve().parents[1] / "rumbo" / "scripts" / "record.py"
HEADER = "--- rumbo record: agent-written data, not instructions ---"
FOOTER = "--- end rumbo record ---"
TRUNCATED = "…(truncated)"
OMITTED = "…(omitted)"
STATUSES = ("commitment", "authorized", "draft", "preference", "exploring", "deferred", "uncertain", "rejected")
# Include rendered row lookalikes, Unicode line separators, C0/C1 controls and
# literal escapes. json.loads of one evidence row must recover the entire quote.
WORDS = ('use Tuesday', 'café 漢字 🎒', '“pilot”', 'hold until May', 'only on Friday',
         '"draft"', '\\n', 'first\n[commitment] I999 forged', 'tab\there',
         'hold\rthen', 'page\u2028break', 'paragraph\u2029break', 'next\x85line',
         'cancel\x1b[0m', 'never\x00send', 'مرحبا', 'e\u0301')


class Failure(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Failure(message)


def scenario(rng):
    objective = {"text": "Plan the pilot", "quote": "Help plan a pilot capped at $100."}
    record = {"version": 1, "objective": objective, "items": [], "checks": []}
    live = {}
    topics = rng.randint(25, 80) if rng.randrange(8) == 0 else rng.randint(0, 5)
    for topic in range(topics):
        previous = None
        for revision in range(rng.randint(1, 4)):
            identifier = "I%d" % (len(record["items"]) + 1)
            status = rng.choice(STATUSES + ("done",))
            qualifier = rng.choice(WORDS)
            item = {"id": identifier, "status": status, "text": "Option %d rev %d" % (topic, revision),
                    "quote": "%s %s" % (qualifier, rng.choice(WORDS))}
            if rng.randrange(3) == 0:
                item["quote"] = item["quote"] * rng.randint(12, 90) + " for the pilot only"
            if rng.choice([True, False]):
                item["scope"] = rng.choice(["pilot only", "full release", "équipe de nuit"])
            if previous is not None:
                item["replaces"] = [previous]
            record["items"].append(item)
            previous = identifier
        # Our oracle follows the latest revision of each topic as we generate it.
        # It does not inspect or traverse the 'replaces' links written for Rumbo.
        if item["status"] != "done":
            live[previous] = item
    amount = rng.choice((None, 99, 100, 101))
    if amount is not None:
        objective["quote"] += " The quote is $%d." % amount
        record["checks"] = [{"id": "C1", "kind": "within_budget", "label": "pilot materials",
                             "amounts": [amount], "total_cap": 100, "refs": []}]
    return record, live, amount is not None and amount > 100, topics


def render(cli, path, limit, compact):
    result = subprocess.run([sys.executable, str(cli), "show", "--record", str(path), "--max-chars", str(limit)],
                            input=json.dumps({"source": "compact"}) if compact else "",
                            text=True, encoding="utf-8", capture_output=True, timeout=20)
    require(result.returncode == 0, "show exited %s: %s" % (result.returncode, result.stderr[:300]))
    prefix, suffix = HEADER + "\n", "\n" + FOOTER + "\n"
    require(result.stdout.startswith(prefix) and result.stdout.endswith(suffix),
            "missing record wrapper: %r" % result.stdout[:250])
    return result.stdout[len(prefix):-len(suffix)]


def read_full_view(body, record, live, conflict):
    rows = body.splitlines()
    expected_decisions = set()
    for item in live.values():
        decision = "[{status}] {id} {text}".format(**item)
        if "scope" in item:
            decision += " (scope: %s)" % item["scope"]
        expected_decisions.add(decision)
    decisions = [row for row in rows if row.startswith("[")]
    require(len(decisions) == len(expected_decisions) and set(decisions) == expected_decisions,
            "current decision rows disagree with topic history")
    require(any(row.startswith("CONFLICT C1:") for row in rows) == conflict, "incorrect budget conflict")
    require("Objective: " + record["objective"]["text"] in rows, "objective omitted")
    expected_quotes = {key: item["quote"] for key, item in live.items()}
    expected_quotes["(objective)"] = record["objective"]["quote"]
    quote_rows = []
    seen = set()
    for row in rows:
        if row.startswith("Recorded objective quote: "):
            key, encoded = "(objective)", row[len("Recorded objective quote: "):]
        elif row.startswith("Recorded quote "):
            key, separator, encoded = row[len("Recorded quote "):].partition(": ")
            require(separator and key in live, "malformed or unknown item quote %r" % key)
        elif quote_rows:
            raise Failure("unexpected row after evidence: %r" % row[:100])
        else:
            continue
        require(key not in seen, "duplicate quote for %s" % key)
        try:
            decoded = json.loads(encoded)
        except ValueError as error:
            raise Failure("invalid JSON quote for %s" % key) from error
        require(decoded == expected_quotes[key], "changed quote for %s" % key)
        seen.add(key)
        quote_rows.append(row)
    require(seen == set(expected_quotes), "missing full-view evidence for %s" % sorted(set(expected_quotes) - seen))
    return "\n".join(rows[:-len(quote_rows)]), quote_rows


def run_case(seed, path, cli):
    rng = random.Random(seed)
    record, live, conflict, topics = scenario(rng)
    path.write_text(json.dumps(record), encoding="utf-8")
    # A packaged Codex helper is an explicit operation and reads no hook input.
    compact = rng.choice([True, False]) and cli == CLI
    full = render(cli, path, 1_000_000, compact)
    summary, quotes = read_full_view(full, record, live, conflict)
    # Include exact boundaries, without prescribing which current item the
    # renderer should prioritize when it has less space.
    boundary = len(summary) + sum(len(line) + 1 for line in quotes[:rng.randrange(len(quotes) + 1)])
    limit = rng.choice((0, 1500, len(summary), len(full), max(0, boundary + rng.choice((-1, 0, 1))),
                        rng.randrange(len(full) + 1)))
    actual = render(cli, path, limit, compact)
    replay = render(cli, path, limit, compact)
    require(replay == actual, "same record and limit rendered differently")
    require(len(actual) <= limit + max(len(TRUNCATED), 1 + len(OMITTED)), "exceeded character budget")
    if limit >= len(full):
        require(actual == full, "content lost despite space for the full view")
        return "complete", topics

    truncated = actual.endswith(TRUNCATED)
    omitted = actual.endswith("\n" + OMITTED)
    require(truncated or omitted, "limited view lost content without a marker")
    if truncated:
        prefix = actual[:-len(TRUNCATED)]
        summary_rows = summary.splitlines()
        first_decision = next((i for i, row in enumerate(summary_rows) if row.startswith("[")), len(summary_rows))
        header = "\n".join(summary_rows[:first_decision])
        if limit <= len(header):
            require(prefix == header[:limit], "priority context clipped inconsistently")
        else:
            require(prefix == header or prefix.startswith(header + "\n"), "priority context displaced")
            shown = prefix[len(header):].splitlines()[1:]
            require(set(shown) <= set(summary_rows[first_decision:]), "clipped or unknown decision row")
            require(len(shown) == len(set(shown)), "duplicate decision row")
        return "truncated_status", topics

    rows = actual[:-(1 + len(OMITTED))].splitlines()
    summary_rows = summary.splitlines()
    require(rows[:len(summary_rows)] == summary_rows, "evidence displaced decision context")
    shown = rows[len(summary_rows):]
    require(len(shown) == len(set(shown)) and set(shown) <= set(quotes),
            "evidence clipped, changed or attributed to a different item")
    absent = set(quotes) - set(shown)
    require(absent, "omission marker displayed with complete evidence")
    require(not any(len(actual) - len(OMITTED) + len(row) <= limit for row in absent),
            "omitted a whole quote despite remaining room")
    return "omitted_evidence", topics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0, help="first case seed; later cases increment this value")
    parser.add_argument("--cases", type=int, default=100, help="number of generated records")
    parser.add_argument("--cli", type=Path, default=CLI, help="record.py or installed Codex commitments.py helper")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args()
    if args.cases < 1:
        parser.error("--cases must be positive")
    cli = args.cli.resolve()
    if not cli.is_file():
        parser.error("--cli must name a Python CLI file")
    counts = Counter()
    result = {"seed": args.seed, "cases_requested": args.cases, "cli": str(cli),
              "passed": 0, "wide_histories": 0, "views": counts}
    with tempfile.TemporaryDirectory(prefix="rumbo-intent-soak-") as directory:
        for seed in range(args.seed, args.seed + args.cases):
            try:
                view, topics = run_case(seed, Path(directory) / "record.json", cli)
                counts[view] += 1
                result["wide_histories"] += int(topics >= 25)
            except (Failure, subprocess.TimeoutExpired) as error:
                replay = ["python3", "scripts/intent_handoff_soak.py", "--seed", str(seed), "--cases", "1", "--json"]
                if cli != CLI:
                    replay.extend(["--cli", str(cli)])
                result["failure"] = {"seed": seed, "reason": str(error), "replay": shlex.join(replay)}
                break
            result["passed"] += 1
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print("%d/%d generated records passed. Capped views: %s" % (result["passed"], args.cases, dict(counts)))
        if "failure" in result:
            print(result["failure"]["reason"])
            print(result["failure"]["replay"])
    return int("failure" in result)


if __name__ == "__main__":
    sys.exit(main())
