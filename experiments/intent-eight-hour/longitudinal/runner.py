"""Bounded single-writer receipt journal for the longitudinal experiment (Linux)."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import sys
import tempfile
import time

sys.dont_write_bytecode = True
NS = 10 ** 9
HOUR = 3600 * NS
FIRST = "2026-12-02T09:53:57Z"
LAST = "2026-12-02T17:46:00Z"
BASE = Path(__file__).resolve().parent
HEX = re.compile(r"[0-9a-f]{64}")
BOOT = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
CLOCK = time.CLOCK_BOOTTIME


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(encoded(obj)).hexdigest()


def instant(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp requires a timezone")
    return int(dt.timestamp() * NS)


def iso(ns):
    return datetime.fromtimestamp(ns / NS, timezone.utc).isoformat(timespec="milliseconds")


def sources():
    return {name: hashlib.sha256((BASE / name).read_bytes()).hexdigest()
            for name in ("runner.py", "benchmark.py")}


def require(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def publish(path, obj):
    """Publish a complete new file without replacing any committed bytes."""
    data = encoded(obj) + b"\n"
    fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        os.unlink(temporary)


@contextmanager
def owner(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "worker.lock").open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("another worker owns this journal") from error
        yield


def configured(args):
    return {"schema": 1, "source_sha256": sources(), "python": platform.python_version(),
            "start_ns": instant(args.start), "deadline_ns": instant(args.deadline),
            "batch_size": args.batch_size, "duty": args.duty, "period_s": args.period_seconds}


def add_counts(total, update):
    require(isinstance(update, dict), "metrics must be dictionaries of integers")
    for key, value in update.items():
        if isinstance(value, dict):
            add_counts(total.setdefault(key, {}), value)
        else:
            require(type(value) is int and value >= 0, "invalid count")
            total[key] = total.get(key, 0) + value


def stamp():
    return [time.time_ns(), time.clock_gettime_ns(CLOCK), time.process_time_ns()]


def batch_result(result, n):
    require(result["cases"] == n and HEX.fullmatch(result["digest"]), "bad benchmark result")
    require(isinstance(result["sample"], list), "sample must be a list")
    check = {}
    add_counts(check, result["counts"])
    return {"count": n, "counts": check, "prediction_gold_sha256": result["digest"],
            "sample_sha256": digest(result["sample"])}


class Journal:
    def __init__(self, directory, config):
        self.directory = directory
        self.config = config
        self.config_sha = digest(config)
        self.reset()

    def reset(self):
        self.head = self.config_sha
        self.events = 0
        self.next_seed = 0
        self.batches = 0
        self.counts = {}
        self.last_wall = self.config["start_ns"]
        self.last_boot_end = None
        self.sum = {key: 0 for key in ("benchmark_wall_ns", "benchmark_cpu_ns",
                    "idle_wall_ns", "idle_cpu_ns", "discarded_wall_ns",
                    "discarded_cpu_ns", "unobserved_before_last_ns", "wall_clock_drift_ns")}

    def absorb(self, item):
        require(item["sequence"] == self.events and item["previous"] == self.head,
                "non-contiguous receipt sequence or hash chain")
        require(item["seed"] == self.next_seed, "discontinuous seed interval")
        kind = item["kind"]
        require(kind in ("benchmark", "idle", "discarded"), "unknown event")
        before, after = item["before"], item["after"]
        wall = after[1] - before[1]
        cpu = after[2] - before[2]
        require(wall >= 0 and cpu >= 0 and after[0] >= before[0], "backward event clock")
        require(before[0] >= self.last_wall, "overlapping receipts or backward realtime clock")
        if self.last_boot_end and self.last_boot_end[0] == item["boot"]:
            require(self.last_boot_end[1] <= before[1], "overlapping boot clocks")
        self.sum["unobserved_before_last_ns"] += before[0] - self.last_wall
        self.sum["wall_clock_drift_ns"] += after[0] - before[0] - wall
        self.sum[kind + "_wall_ns"] += wall
        self.sum[kind + "_cpu_ns"] += cpu
        if kind == "benchmark":
            require(item["count"] == self.config["batch_size"] and
                    HEX.fullmatch(item["prediction_gold_sha256"]) and
                    HEX.fullmatch(item["sample_sha256"]), "bad committed batch")
            if self.batches % 32 == 0:
                require(digest(item["sample"]) == item["sample_sha256"], "raw sample mismatch")
            add_counts(self.counts, item["counts"])
            self.next_seed += item["count"]
            self.batches += 1
        self.events += 1
        self.last_wall = after[0]
        self.last_boot_end = (item["boot"], after[1])
        self.head = digest(item)

    def append(self, kind, before, after, **payload):
        item = {"sequence": self.events, "previous": self.head, "kind": kind,
                "seed": self.next_seed, "boot": BOOT, "pid": os.getpid(),
                "before": before, "after": after, **payload}
        destination = self.directory / "events" / f"{self.events:08d}.json"
        self.absorb(item)
        publish(destination, item)

    def summary(self, asof):
        return {"schema": 1, "asof_utc": iso(asof), "config_sha256": self.config_sha,
                "head_sha256": self.head, "events": self.events, "batches": self.batches,
                "seeds": [0, self.next_seed], "last_event_utc": iso(self.last_wall),
                "counts_sha256": digest(self.counts), **self.sum,
                "unobserved_after_last_ns": max(0, asof - self.last_wall)}


def load(directory, cutoff_events=None, asof=None, replay=None):
    config = read(directory / "config.json")
    require(config["source_sha256"] == sources(), "frozen source hash mismatch")
    journal = Journal(directory, config)
    files = sorted((directory / "events").glob("*.json"))
    if cutoff_events is not None:
        require(0 <= cutoff_events <= len(files), "checkpoint number out of range")
        files = files[:cutoff_events]
    if replay:
        from benchmark import run_batch
    # The first and last batch plus a hash-selected ~1/16 sample span the run.
    last_batch = next((f for f in reversed(files) if read(f)["kind"] == "benchmark"), None) if replay else None
    replayed = 0
    for expected, path in enumerate(files):
        require(path.name == f"{expected:08d}.json", "receipt missing or misnamed")
        item = read(path)
        if asof is not None and item["after"][0] > asof:
            break
        if item["kind"] == "benchmark" and replay and (
                replay == "full" or journal.batches == 0 or path == last_batch
                or int(digest([journal.config_sha, item["seed"]])[:8], 16) % 16 == 0):
            result = run_batch(item["seed"], item["count"])
            fields = batch_result(result, item["count"])
            require(all(item[key] == value for key, value in fields.items()),
                    f"benchmark replay mismatch at seed {item['seed']}")
            replayed += item["count"]
        journal.absorb(item)
    return journal, replayed


def anchors(journal, now, create, require_all=False):
    """Every matured hour anchors only events completed by its exact boundary."""
    cfg = journal.config
    boundary = cfg["start_ns"] + HOUR
    hour = 1
    while boundary <= min(now, cfg["deadline_ns"]):
        path = journal.directory / f"hour-{hour:02d}.json"
        if not (create and path.exists()):
            prefix, _ = load(journal.directory, asof=boundary)
            summary = prefix.summary(boundary)
            if path.exists():
                require(read(path) == summary, f"hour {hour} anchor mismatch")
            elif create:
                publish(path, summary)
            elif require_all:
                raise ValueError(f"hour {hour} anchor missing")
        boundary += HOUR
        hour += 1


def close(journal):
    path = journal.directory / "final.json"
    cfg = journal.config
    require(time.time_ns() >= cfg["deadline_ns"], "deadline has not arrived")
    anchors(journal, cfg["deadline_ns"], True)
    # A deadline interrupt can finish recording a discarded attempt just after cutoff.
    result = journal.summary(max(cfg["deadline_ns"], journal.last_wall))
    result["deadline_utc"] = iso(cfg["deadline_ns"])
    if path.exists():
        require(read(path) == result, "final anchor mismatch")
    else:
        publish(path, result)
    return result


class Paused(Exception):
    pass


def run(args):
    directory = args.data
    config = configured(args)
    require(0 < config["duty"] <= 1 and config["period_s"] >= 0 and config["batch_size"] > 0,
            "batch size and duty must be positive, period must be nonnegative")
    require(config["start_ns"] <= time.time_ns() and config["start_ns"] < config["deadline_ns"],
            "invalid experiment window or window has not started")
    with owner(directory):
        (directory / "events").mkdir(exist_ok=True)
        path = directory / "config.json"
        if path.exists():
            require(read(path) == config, "resume requires original configuration and source")
        else:
            require(time.time_ns() < config["deadline_ns"], "cannot start after deadline")
            publish(path, config)
        journal, _ = load(directory)
        if (directory / "final.json").exists():
            return close(journal)
        from benchmark import run_batch
        stopping = False
        measuring = False

        def halt(signum, frame):
            nonlocal stopping
            stopping = True
            if measuring:
                raise Paused

        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGALRM):
            signal.signal(sig, halt)
        while not stopping and time.time_ns() < config["deadline_ns"]:
            require(config["source_sha256"] == sources(), "source changed during run")
            anchors(journal, time.time_ns(), True)
            remaining = (config["deadline_ns"] - time.time_ns()) / NS
            if remaining <= 0:
                break
            before = stamp()
            try:
                measuring = True
                signal.setitimer(signal.ITIMER_REAL, remaining)
                result = run_batch(journal.next_seed, config["batch_size"])
            except Paused:
                measuring = False
                after = stamp()
                journal.append("discarded", before, after, reason="stop_during_batch")
                break
            finally:
                measuring = False
                signal.setitimer(signal.ITIMER_REAL, 0)
            after = stamp()
            if after[0] > config["deadline_ns"]:
                journal.append("discarded", before, after, reason="past_deadline")
                break
            payload = batch_result(result, config["batch_size"])
            if journal.batches % 32 == 0:
                payload["sample"] = result["sample"]
            journal.append("benchmark", before, after, **payload)
            elapsed = (after[1] - before[1]) / NS
            # CPU-based duty limiting avoids counting waits inside benchmark as CPU.
            cpu = (after[2] - before[2]) / NS
            delay = max(0, cpu / config["duty"] - elapsed, config["period_s"] - elapsed)
            until = min(time.time_ns() + int(delay * NS), config["deadline_ns"])
            while not stopping and time.time_ns() < until:
                before_idle = stamp()
                next_hour = config["start_ns"] + (1 + (before_idle[0] - config["start_ns"]) // HOUR) * HOUR
                try:
                    measuring = True
                    time.sleep(max(0, min(until, next_hour) - time.time_ns()) / NS)
                except Paused:
                    pass
                finally:
                    measuring = False
                journal.append("idle", before_idle, stamp())
                anchors(journal, time.time_ns(), True)
        if time.time_ns() >= config["deadline_ns"]:
            return close(journal)
        return journal.summary(time.time_ns())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("run", "audit", "snapshot", "close"):
        p = sub.add_parser(cmd)
        p.add_argument("--data", type=Path, required=True)
        if cmd == "run":
            p.add_argument("--start", default=FIRST)
            p.add_argument("--deadline", default=LAST)
            p.add_argument("--batch-size", type=int, default=2048)
            p.add_argument("--duty", type=float, default=.75)
            p.add_argument("--period-seconds", type=float, default=0)
        elif cmd in ("audit", "snapshot"):
            p.add_argument("--counts", action="store_true")
            p.add_argument("--require-closed", action="store_true", help="require final and all mature hourly anchors")
            p.add_argument("--replay", choices=("sample", "full"))
            p.add_argument("--cutoff", type=int, help="verify precisely this many event receipts")
    args = parser.parse_args()
    if args.command == "run":
        result = run(args)
    elif args.command == "close":
        with owner(args.data):
            journal, _ = load(args.data)
            result = close(journal)
    else:
        now = time.time_ns()
        final = args.data / "final.json"
        closed = final.exists()
        if args.require_closed:
            require(closed and args.cutoff is None, "complete closed journal is required")
        journal, replayed = load(args.data, cutoff_events=args.cutoff, replay=args.replay)
        asof = journal.last_wall if args.cutoff is not None else max(
            journal.last_wall, min(now, journal.config["deadline_ns"]))
        result = journal.summary(asof)
        if args.cutoff is None:
            anchors(journal, now, False, require_all=closed)
            if closed:
                expected = journal.summary(max(journal.config["deadline_ns"], journal.last_wall))
                expected["deadline_utc"] = iso(journal.config["deadline_ns"])
                require(read(final) == expected, "final anchor mismatch")
        result["replayed_cases"] = replayed
        result["closed"] = closed
        if args.counts:
            result["counts"] = journal.counts
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        sys.exit(f"receipt verification failed: {error}")
