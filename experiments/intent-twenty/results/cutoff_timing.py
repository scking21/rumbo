"""Cross-check immutable campaign timestamps and native receipts after audit.collect.

campaign.fetch_timing samples CLOCK_REALTIME before CLOCK_MONOTONIC. UTC strings
truncate to milliseconds. Across the whole attempt we allow 2 seconds of
clock-offset disagreement (the runner's per-observation clock threshold) plus
1 ms for truncation. We require ordered UTC observations independently. No
CLOCK_BOOTTIME observation was recorded by a worker. On Linux it includes
suspend, so an operator's stop value is only an upper bound for monotonic rows.
"""
from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
from uuid import UUID


CLOCK_OFFSET_TOLERANCE_NS = 2_001_000_000
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() == timedelta(0), f"Expected an explicit UTC timestamp: {value!r}")
    return parsed


def ns(value):
    delta = value - EPOCH
    return (delta.days * 86_400 + delta.seconds) * 10**9 + delta.microseconds * 1_000


def read(path):
    return json.loads(path.read_bytes())


def batches(slot):
    path = slot / "batches.jsonl"
    if path.exists():
        handle = path.open("rt", encoding="utf-8")
    else:
        handle = gzip.open(slot / "batches.jsonl.gz", "rt", encoding="utf-8")
    with handle:
        for line in handle:
            yield json.loads(line)


def validate(folder, report, cutoff_utc, stopped_boottime_ns=None, stopped_monotonic_ns=None):
    """Check a frozen audit.collect report and native receipts. Return JSON-safe evidence."""
    folder = Path(folder)
    require(cutoff_utc.utcoffset() is not None, "Cutoff must be timezone-aware")
    for value in (stopped_boottime_ns, stopped_monotonic_ns):
        if value is not None:
            require(type(value) is int and value > 0, "Invalid stop clock sample")

    cfg = read(folder / "config.json")
    gate = read(folder / "start.json")
    gate_utc = timestamp(gate["utc"])
    gate_ns = gate["monotonic_ns"]
    gate_utc_ns = ns(gate_utc)
    cutoff_ns = ns(cutoff_utc)
    registered = timestamp(cfg["registered_utc"])
    require(registered <= gate_utc < cutoff_utc, "Run registration or gate lies outside its window")
    require(type(gate_ns) is int and gate_ns > 0, "Invalid monotonic launch gate")
    require(cfg["boot_id"] == str(UUID(cfg["boot_id"])), "Invalid registered Linux boot ID")
    require(cfg["seconds"] > 0 and cfg["batch_seconds"] > 0 and cfg["max_gap"] > 0, "Invalid timing configuration")
    names = cfg["lanes"]
    require(len(names) > 0 and len(set(names)) == len(names), "Invalid configured roster")
    require(set(names) == set(report["lanes"]), "Report roster differs from configuration")
    require(cfg["attempt"] == report["attempt"] and cfg["commit"] == report["source_commit"] and
            cfg["seconds"] == report["target_seconds"], "Report describes another run configuration")
    require(type(cfg["supervisor_pid"]) is int and cfg["supervisor_pid"] > 0, "Invalid supervisor PID")
    seen_pids = {cfg["supervisor_pid"]}
    for receipt_name in ("stop.json", "finished.json"):
        receipt_path = folder / receipt_name
        if receipt_path.exists():
            receipt = read(receipt_path)
            if "utc" in receipt:
                require(gate_utc <= timestamp(receipt["utc"]) <= cutoff_utc, f"{receipt_name} UTC outside window")
            if "gate" in receipt:
                require(receipt["gate"] == gate, f"{receipt_name} names another gate")
            if "attempt" in receipt:
                require(receipt["attempt"] == cfg["attempt"], f"{receipt_name} names another attempt")

    results = {}
    max_offset_error = 0
    batch_ns = int(cfg["batch_seconds"] * 10**9)
    gap_ns = int(cfg["max_gap"] * 10**9)
    for name in names:
        slot = folder / name
        summary = report["lanes"][name]
        ready = read(slot / "ready.json")
        pid = ready["pid"]
        require(type(pid) is int and pid > 0 and pid not in seen_pids, f"{name}: invalid or duplicate worker PID")
        seen_pids.add(pid)
        require(registered <= timestamp(ready["ready"]) <= gate_utc, f"{name}: readiness outside launch window")

        first_work = None
        previous_end_utc_ns = gate_utc_ns
        previous_end_ns = gate_ns
        previous_beat = None
        latest_beat = None
        count = 0
        for idx, row in enumerate(batches(slot)):
            start, end = row["begin_ns"], row["end_ns"]
            start_utc_ns, end_utc_ns = ns(timestamp(row["begin_utc"])), ns(timestamp(row["end_utc"]))
            require(row["batch"] == idx and row["lane"] == name, f"{name}: wrong batch ordinal or lane")
            require(previous_end_ns <= start < end, f"{name}/{idx}: monotonic bounds went backwards")
            require(previous_end_utc_ns <= start_utc_ns <= end_utc_ns <= cutoff_ns, f"{name}/{idx}: UTC outside window or backwards")
            require(batch_ns <= end - start <= batch_ns + gap_ns, f"{name}/{idx}: incompatible batch duration")
            if stopped_monotonic_ns is not None:
                require(end <= stopped_monotonic_ns, f"{name}/{idx}: end exceeds operator CLOCK_MONOTONIC stop sample")
            if stopped_boottime_ns is not None:
                require(end <= stopped_boottime_ns, f"{name}/{idx}: end exceeds operator CLOCK_BOOTTIME upper bound")
            for utc_ns, mono_ns in ((start_utc_ns, start), (end_utc_ns, end)):
                delta = abs((utc_ns - gate_utc_ns) - (mono_ns - gate_ns))
                require(delta <= CLOCK_OFFSET_TOLERANCE_NS, f"{name}/{idx}: UTC and monotonic clocks diverged by {delta} ns from gate")
                max_offset_error = max(max_offset_error, delta)
            if idx == 0:
                first_work = row["first_work_ns"]
                require(gate_ns <= first_work <= start <= gate_ns + gap_ns, f"{name}: first work outside shared launch window")
                require(start == summary["first_begin_ns"] and row["begin_utc"] == summary["first_utc"], f"{name}: start differs from audit")
            require(first_work == row["first_work_ns"], f"{name}/{idx}: first-work timestamp changed")
            previous_end_utc_ns, previous_end_ns = end_utc_ns, end
            previous_beat, latest_beat = latest_beat, {k: row[k] for k in ("batch", "end_ns", "first_work_ns", "total_credited_ns", "chain")}
            count += 1
        require(count > 0 and count == summary["batches"], f"{name}: batch count differs from audit")
        require(previous_end_ns == summary["last_end_ns"] and previous_end_utc_ns == ns(timestamp(summary["last_utc"])),
                f"{name}: end differs from audit")
        require(latest_beat["total_credited_ns"] == summary["credited_ns"] and latest_beat["chain"] == summary["chain"],
                f"{name}: tail differs from audit")

        done_path = slot / "done.json"
        has_done = done_path.is_file()
        if has_done:
            require(read(done_path) == {"batches": count, "next_seed": summary["next_seed"], "credited_ns": summary["credited_ns"],
                                        "last_chain": summary["chain"]}, f"{name}: closing receipt differs from audited tail")
        beat_state = "absent"
        if (slot / "heartbeat.json").is_file():
            beat = read(slot / "heartbeat.json")
            if beat == latest_beat:
                beat_state = "matches_tail"
            else:
                # The worker fsyncs its batch before replacing the heartbeat. Killing
                # it between these writes can leave one previous, genuine heartbeat.
                require(not has_done and previous_beat is not None and beat == previous_beat,
                        f"{name}: heartbeat differs from archived ledger")
                beat_state = "matches_penultimate_batch"
        results[name] = {"ready_pid": pid, "first_work_ns": first_work, "done_receipt": has_done, "heartbeat": beat_state}
    return {"clock": "CLOCK_MONOTONIC", "utc_clock": "CLOCK_REALTIME", "utc_precision": "milliseconds",
            "linux_boot_id": cfg["boot_id"], "gate": gate, "cutoff_utc": cutoff_utc.astimezone(timezone.utc).isoformat(),
            "stopped_boottime_ns_upper_bound": stopped_boottime_ns, "stopped_monotonic_ns": stopped_monotonic_ns,
            "clock_offset_tolerance_ns": CLOCK_OFFSET_TOLERANCE_NS, "max_abs_gate_offset_difference_ns": max_offset_error,
            "checked_batches": sum(r["batches"] for r in report["lanes"].values()), "lanes": results}
