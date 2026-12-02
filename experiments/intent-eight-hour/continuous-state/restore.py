"""Rebuild a lost or older state journal from complete, hashed public increments."""
import gzip
import hashlib
import json

ZERO = "0" * 64


def read(path):
    return json.loads(path.read_bytes())


def packed(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def restore(db, folder, progress):
    manifests = [(read(path), path.parent) for path in folder.glob("*/manifest.json")]
    manifests.sort(key=lambda item: (item[0]["first_i"], item[0]["captured_utc"]))
    if not manifests:
        return 0
    loaded = 0
    initial_size = progress["completed_units"]
    previous, expected_i = ZERO, 0
    with db:
        for m, path in manifests:
            if m["first_i"] != expected_i or m["previous_chain"] != previous:
                raise ValueError("Public increments are missing or out of sequence")
            if m["stop_i_exclusive"] <= initial_size:
                expected_i, previous = m["stop_i_exclusive"], m["chain"]
                if expected_i and db.execute("select chain from jobs where i=?", (expected_i-1,)).fetchone() != (previous,):
                    raise ValueError("Local prefix conflicts with a published checkpoint")
                continue
            raw = path / "rows.jsonl.gz"
            with raw.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest() != m["row_file_sha256"]:
                    raise ValueError("Damaged public archive")
            with gzip.open(raw,"rt") as lines:
                for line in lines:
                    entry = json.loads(line)
                    body = entry["body"]
                    row = json.loads(body)
                    head = hashlib.sha256(bytes.fromhex(previous)+body.encode()).hexdigest()
                    if entry["i"] != expected_i or head != entry["chain"] or entry["id"] != row["unit_id"]:
                        raise ValueError("Malformed or discontinuous archived row")
                    if expected_i >= initial_size:
                        db.execute("insert into jobs values(?,?,?,?)", (expected_i, row["unit_id"], body, head))
                        for c in row["conditions"].values():
                            forecast = {"margin":c["margin"],"span_chars":c["span"]}
                            saved = db.execute("select forecast from cache where hash=?", (c["input"],)).fetchone()
                            if saved:
                                orig = json.loads(saved[0])
                                if orig["margin"] != forecast["margin"] or orig["span_chars"] != forecast["span_chars"]:
                                    raise ValueError("Same archived model input has contradictory predictions")
                            else:
                                db.execute("insert into cache values(?,?)", (c["input"],packed(forecast)))
                            progress["real_calls"] += c["num_calls"]
                            progress["inference_wall_ns"] += c["wall_ns"]
                            progress["inference_cpu_ns"] += c["cpu_ns"]
                        progress["completed_units"] += 1
                        progress["working_wall_ns"] += row["work_ns"]
                        progress["active_start_utc"] = progress["active_start_utc"] or row["start_utc"]
                        progress.update({"last_utc":row["end_utc"],"phase":row["phase"],"run":row["run"],"chain":head})
                        loaded += 1
                    elif db.execute("select chain from jobs where i=?",(expected_i,)).fetchone() != (head,):
                        raise ValueError("Local and published row disagree")
                    expected_i, previous = expected_i+1, head
            if expected_i != m["stop_i_exclusive"] or previous != m["chain"]:
                raise ValueError("Unexpected end of archive")
        if loaded:
            db.execute("insert or replace into meta values('progress',?)",(packed(progress),))
    return loaded
