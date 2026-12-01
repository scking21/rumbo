"""Run one process per experiment, with a shared gate and a verifiable batch ledger."""
import argparse
import collections
import datetime
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import platform
from pathlib import Path
import subprocess
import sys
import time
import traceback

BASE = Path(__file__).resolve().parent
ZERO = "0" * 64
FIELDS = {"case", "gold", "baseline", "candidate", "slice"}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat(timespec="milliseconds")


def save(path, obj):
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("wb") as handle:
        handle.write(encode(obj) + b"\n")
        handle.flush()
        os.fsync(handle.fileno())
    temp.replace(path)


def read(path):
    return json.loads(path.read_bytes())


def append(path, data):
    with path.open("ab") as handle:
        handle.write(data + b"\n")
        handle.flush()
        os.fsync(handle.fileno())


def load_lane(name):
    root = BASE / "lanes" / name
    sys.path.insert(0, str(root))
    path = root / "experiment.py"
    spec = importlib.util.spec_from_file_location("lane_" + name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def update_sketch(registers, public_bytes):
    word = int.from_bytes(hashlib.blake2b(public_bytes, digest_size=8).digest(), "big")
    index = word >> 56
    rank = 57 - (word & ((1 << 56) - 1)).bit_length()
    registers[index] = max(registers[index], rank)


def estimate(registers):
    m = len(registers)
    rough = (0.7213 / (1 + 1.079 / m)) * m * m / sum(2.0 ** -r for r in registers)
    if rough <= 2.5 * m and 0 in registers:
        rough = m * math.log(m / registers.count(0))
    return round(rough)


def tally(row, counts, digest, registers):
    if set(row) != FIELDS or not isinstance(row["slice"], str):
        raise ValueError("Unexpected trial schema")
    # Canonical bytes also distinguish JSON true from 1 and arrays from objects.
    gold = encode(row["gold"])
    baseline, candidate = encode(row["baseline"]) == gold, encode(row["candidate"]) == gold
    bucket = (0 if baseline else 2) + (0 if candidate else 1)
    counts[row["slice"]][bucket] += 1
    digest.update(encode(row))
    digest.update(b"\n")
    update_sketch(registers, encode(row["case"]))
    return bucket


def fetch_timing():
    return time.time_ns(), time.monotonic_ns(), time.process_time_ns()


def check_gap(before, after, max_gap):
    wall, mono, cpu = [b - a for a, b in zip(before, after)]
    if min(wall, mono, cpu) < 0 or max(wall, mono) > max_gap * 1e9 or abs(wall - mono) > 2e9:
        raise RuntimeError(f"Clock discontinuity or worker stall: wall={wall}, monotonic={mono}, cpu={cpu}")
    return min(wall, mono)


def run_worker(folder, name):
    os.nice(5)
    slot = folder / name
    slot.mkdir()
    cfg = read(folder / "config.json")
    impl = load_lane(name)
    seed = cfg["attempt"] * 10**14 + int(name.split("_", 1)[0]) * 10**11
    sample_keys = set()
    prior = ZERO
    sequence = 0
    last = None
    total = 0
    save(slot / "ready.json", {"pid": os.getpid(), "ready": iso(time.time())})
    while not (folder / "start.json").exists():
        if os.getppid() != cfg["supervisor_pid"]:
            raise RuntimeError("Supervisor exited before launch")
        time.sleep(0.05)
    start_gate = read(folder / "start.json")["monotonic_ns"]
    time.sleep(max(0, (start_gate - time.monotonic_ns()) / 1e9))
    first = fetch_timing()
    if first[1] - start_gate > cfg["max_gap"] * 1e9:
        raise RuntimeError("Missed the common launch gate")
    while not (folder / "stop.json").exists():
        if os.getppid() != cfg["supervisor_pid"]:
            raise RuntimeError("Supervisor exited during the attempt")
        before = fetch_timing()
        checkpoint_gap = 0 if last is None else before[1] - last[1]
        if last is not None:
            check_gap(last, before, cfg["max_gap"])
        last = before
        until = before[1] + int(cfg["batch_seconds"] * 1e9)
        digest = hashlib.sha256()
        counts = collections.defaultdict(lambda: [0, 0, 0, 0])
        registers = [0] * 256
        initial = seed
        span = 0
        longest_observation = 0
        examples = []
        while last[1] < until:
            for _ in range(8):
                try:
                    row = impl.trial(seed)
                    bucket = tally(row, counts, digest, registers)
                except Exception:
                    save(slot / "failure.json", {"seed": seed, "utc": iso(time.time()), "trace": traceback.format_exc()})
                    raise
                key = row["slice"], bucket
                if key not in sample_keys and len(sample_keys) < 256:
                    examples.append({"seed": seed, "outcome": bucket, "row": row})
                    sample_keys.add(key)
                seed += 1
            stamp = fetch_timing()
            longest_observation = max(longest_observation, stamp[1] - last[1], stamp[0] - last[0])
            span += check_gap(last, stamp, cfg["max_gap"])
            last = stamp
        total += span
        row = {"lane": name, "batch": sequence, "first_seed": initial, "trials": seed - initial,
               "first_work_ns": first[1], "begin_ns": before[1], "end_ns": last[1],
               "begin_utc": iso(before[0] / 1e9), "end_utc": iso(last[0] / 1e9),
               "credited_ns": span, "total_credited_ns": total, "cpu_ns": last[2] - before[2],
               "max_observation_gap_ns": longest_observation, "checkpoint_gap_ns": checkpoint_gap,
               "slices": counts, "public_hll": bytes(registers).hex(), "result_sha256": digest.hexdigest(),
               "previous": prior}
        prior = hashlib.sha256(encode(row)).hexdigest()
        row["chain"] = prior
        # Write sample evidence before committing the batch heartbeat.
        if examples:
            append(slot / "examples.jsonl", b"\n".join(map(encode, examples)))
        append(slot / "batches.jsonl", encode(row))
        save(slot / "heartbeat.json", {k: row[k] for k in ("batch", "end_ns", "first_work_ns", "total_credited_ns", "chain")})
        sequence += 1
    save(slot / "done.json", {"batches": sequence, "next_seed": seed, "credited_ns": total, "last_chain": prior})


def supervise(args):
    root = args.directory.resolve()
    root.mkdir(parents=True, exist_ok=True)
    with (root / "supervisor.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (root / "complete.json").exists():
            return
        names = sorted(p.parent.name for p in (BASE / "lanes").glob("*/experiment.py"))
        if len(names) != args.lanes or len({int(n.split("_", 1)[0]) for n in names}) != len(names):
            raise RuntimeError("Unexpected lane roster")
        folders = sorted(root.glob("attempt-*"))
        if folders and not (folders[-1] / "finished.json").exists():
            raise RuntimeError("Inspect and close the unfinished attempt before starting a replacement")
        attempt = len(folders) + 1
        folder = root / f"attempt-{attempt:03}"
        folder.mkdir()
        cfg = {"attempt": attempt, "lanes": names, "seconds": args.seconds, "max_gap": args.max_gap,
               "batch_seconds": args.batch_seconds, "supervisor_pid": os.getpid(), "registered_utc": iso(time.time()),
               "python": sys.version, "platform":platform.platform(),
               "boot_id":Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
               "cpu_quota":Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
               "affinity_cores":len(os.sched_getaffinity(0)), "commit": subprocess.check_output(["git","rev-parse","HEAD"],cwd=BASE,text=True).strip()}
        save(folder / "config.json", cfg)
        children = {}
        try:
            for name in names:
                with (folder / (name + ".log")).open("ab") as log:
                    children[name] = subprocess.Popen([sys.executable, "-B", __file__, "worker", str(folder), name],
                                                       stdout=log, stderr=subprocess.STDOUT,
                                                       env={**os.environ, "PYTHONHASHSEED":"0"})
            def check():
                ended = {name: proc.poll() for name,proc in children.items() if proc.poll() is not None}
                if ended:
                    raise RuntimeError(f"Workers exited: {ended}")
            deadline = time.monotonic() + 90
            while not all((folder / n / "ready.json").is_file() for n in names):
                check()
                if time.monotonic() > deadline:
                    raise RuntimeError("A worker failed to become ready")
                time.sleep(0.1)
            now = fetch_timing()
            gate = {"monotonic_ns": now[1] + 2_000_000_000, "utc": iso(now[0] / 1e9 + 2)}
            save(folder / "start.json", gate)
            required = int(args.seconds * 1e9)
            while True:
                check()
                now_ns = time.monotonic_ns()
                beats = [read(folder / n / "heartbeat.json") for n in names if (folder / n / "heartbeat.json").is_file()]
                stale = any(now_ns - beat["end_ns"] > (args.batch_seconds + 2 * args.max_gap + 10) * 1e9 for beat in beats)
                if stale or (len(beats) < len(names) and now_ns - gate["monotonic_ns"] > (args.batch_seconds + 2 * args.max_gap + 10) * 1e9):
                    raise RuntimeError("Missing or stale worker checkpoint")
                if len(beats) == len(names):
                    shared = min(b["end_ns"] for b in beats) - max(b["first_work_ns"] for b in beats)
                    minimum = min(b["total_credited_ns"] for b in beats)
                    save(root / "progress.json", {"utc":iso(time.time()),"attempt":attempt,"lanes":len(beats),
                                                  "shared_seconds":shared/1e9,"min_credited_seconds":minimum/1e9})
                    if min(shared, minimum) >= required:
                        break
                time.sleep(min(3, args.batch_seconds / 2))
            save(folder / "stop.json", {"utc": iso(time.time()), "reason":"threshold measured for every lane"})
            for name, proc in children.items():
                if proc.wait(timeout=args.batch_seconds + args.max_gap + 30) != 0:
                    raise RuntimeError(f"{name} failed while closing")
            receipt = {"status": "complete", "attempt":attempt, "utc":iso(time.time()), "gate": gate}
            save(folder / "finished.json", receipt)
            save(root / "complete.json", receipt)
        except BaseException:
            save(folder / "finished.json", {"status":"interrupted", "utc":iso(time.time()), "error":traceback.format_exc()})
            raise
        finally:
            for proc in children.values():
                if proc.poll() is None:
                    proc.terminate()
            for proc in children.values():
                if proc.poll() is None:
                    proc.wait(timeout=15)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    main = sub.add_parser("run")
    main.add_argument("directory", type=Path)
    main.add_argument("--seconds", type=float, default=10800)
    main.add_argument("--lanes", type=int, default=20)
    main.add_argument("--batch-seconds", type=float, default=25)
    main.add_argument("--max-gap", type=float, default=12)
    child = sub.add_parser("worker")
    child.add_argument("directory", type=Path)
    child.add_argument("name")
    opts = parser.parse_args()
    if opts.mode == "worker":
        run_worker(opts.directory.resolve(), opts.name)
    else:
        if min(opts.seconds, opts.lanes, opts.batch_seconds, opts.max_gap) <= 0:
            parser.error("Durations and worker count must be positive")
        supervise(opts)
