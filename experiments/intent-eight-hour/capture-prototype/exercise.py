"""Run the frozen examples against saved synthetic inputs and the source-witness library."""

import argparse
import hashlib
import json
from pathlib import Path

from capture import Source, WitnessJournal

HERE = Path(__file__).resolve().parent
ARCHIVES = HERE.parent / "source-contract/evidence/archives"
KEY = hashlib.sha256(b"public test vector; do not use this key outside the fixtures").digest()
QUOTE = "Saturday."


def encoded(rows):
    return b"".join((json.dumps(row, separators=(",", ":")) + "\n").encode() for row in rows)


def visible(obj):
    if isinstance(obj, Source):
        return obj.coordinates()
    if isinstance(obj, (list, tuple)):
        return [visible(e) for e in obj]
    if isinstance(obj, dict):
        return {k: visible(v) for k, v in obj.items()}
    return obj


class Trial:
    def __init__(self):
        self.matrix = json.loads((HERE / "design/tests.json").read_text())
        self.rows = []
        self.app = WitnessJournal(KEY)
        self.snap = (ARCHIVES / "anthropic-uuid/original.jsonl").read_bytes()
        self.events = [json.loads(s) for s in self.snap.splitlines()]
        self.session = self.events[0]["sessionId"]
        self.first, self.second = (self.events[i]["uuid"] for i in (1, 3))
        self.baseline = json.loads((HERE / "evidence/baseline.json").read_bytes())
        normal = self.baseline["identical_observations"]
        self.foreign = normal["foreign_archive"]["session_id"]
        self.prompt_ids = [e["prompt_id"] for e in normal["prompt_observations"]]
        self.hooks = [{"hook_event_name": "UserPromptSubmit", "session_id": self.session, "prompt_id": eid,
                       "prompt": QUOTE, "transcript_path": "/synthetic-only/working.jsonl", "cwd": "/fixture"}
                      for eid in self.prompt_ids]

    def add(self, group, name, obs, passed):
        self.rows.append({"group": group, "test": name, "expected": dict(self.matrix[group])[name],
                          "observed": visible(obs), "passed": bool(passed)})

    def read(self, data, event=None, app=None):
        return (app or self.app).observe_row(self.session, self.first if event is None else event, lambda: data)

    def hooks_trial(self):
        add = lambda *args: self.add("hook", *args)
        self.h1, self.h2 = [self.app.observe_submit(h) for h in self.hooks]
        add("two_identical_prompts", [self.h1, self.h2], self.h1 and self.h2 and self.h1 != self.h2)
        before = self.app.entries.copy()
        repeat = self.app.observe_submit(self.hooks[0])
        add("redelivery_same_identity_content", repeat, repeat == self.h1 and self.app.entries == before)
        self.remote = self.app.observe_submit(dict(self.hooks[0], session_id=self.foreign))
        add("same_prompt_uuid_other_session", self.remote, self.remote and self.remote != self.h1)
        altered = WitnessJournal(KEY)
        old = altered.observe_submit(self.hooks[0])
        new = altered.observe_submit(dict(self.hooks[0], prompt="Monday."))
        restored = altered.observe_submit(self.hooks[0])
        check = altered.inspect(QUOTE, old)
        add("same_coordinate_changed_text", [new, restored, check],
            old and new is None and restored is None and check["display"] == "no_verified_text")
        no_id = dict(self.hooks[0])
        no_id.pop("prompt_id")
        for name, data in (("missing_prompt_id", no_id),
                           ("non_uuid_id", dict(self.hooks[0], prompt_id="authored E12")),
                           ("empty_prompt", dict(self.hooks[0], prompt="  ")),
                           ("stop_has_id_and_transcript", dict(self.hooks[0], hook_event_name="Stop")),
                           ("codex_local_quote_only", {"quote": QUOTE})):
            val = self.app.observe_submit(data)
            add(name, val, val is None)
        missing = WitnessJournal(KEY).inspect(QUOTE, self.h1)
        add("unobserved_hook", missing, missing["display"] == "no_verified_text")
        unmounted = WitnessJournal(KEY).observe_submit(dict(self.hooks[0], transcript_path="/absent-source"))
        add("missing_transcript_at_submit", unmounted, unmounted == self.h1 and unmounted.kind == "hook-prompt")

    def archive_trial(self):
        add = lambda *args: self.add("archive", *args)
        self.r1 = self.read(self.snap, self.first)
        self.r2 = self.read(self.snap, self.second)
        add("two_identical_rows_external_select", [self.r1, self.r2],
            self.r1 and self.r2 and self.r1 != self.r2 and self.r1.event == self.first and self.r2.event == self.second)
        for name, key in (("no_external_row_id", None), ("only_matching_text", QUOTE)):
            val = self.app.observe_row(self.session, key, lambda: self.snap)
            add(name, val, val is None)
        self.coincident = self.app.observe_submit(dict(self.hooks[0], prompt_id=self.first))
        only_hook = WitnessJournal(KEY)
        h = only_hook.observe_submit(dict(self.hooks[0], prompt_id=self.first))
        val = only_hook.inspect(QUOTE, self.r1, bound_source=h)
        add("coincident_hook_id_and_row_uuid", val, self.r1 != self.coincident and val["display"] == "no_verified_text")
        separate = WitnessJournal(KEY)
        before = self.read(self.snap[:-1], app=separate)
        after = self.read(self.snap, app=separate)
        add("unterminated_tail_then_completed", [before, after], before is None and after == self.r1)
        blank = self.read(self.snap + b"malformed\n")
        add("malformed_line_anywhere", blank, blank is None)
        seq = iter([self.snap, self.snap + self.snap.splitlines(keepends=True)[0]])
        unstable = self.app.observe_row(self.session, self.first, lambda: next(seq))
        stable = self.read(self.snap)
        add("snapshots_differ_then_settle", [unstable, stable], unstable is None and stable == self.r1)
        retained = [self.read((ARCHIVES / f"anthropic-uuid/{name}.jsonl").read_bytes())
                    for name in ("appended", "reformatted")]
        add("other_rows_append_or_reserialize", retained, all(r == self.r1 for r in retained))
        edited = list(self.events)
        edited[1] = dict(edited[1], parentUuid=self.second)
        tmp = WitnessJournal(KEY)
        old = self.read(self.snap, app=tmp)
        newer = self.read(encoded(edited), app=tmp)
        status = tmp.inspect(QUOTE, old)
        add("row_envelope_rewritten_same_text", [newer, status], old and newer is None and status["display"] == "no_verified_text")
        for name, source in (("duplicate_native_row_uuid", self.snap + encoded([self.events[1]])),
                             ("missing_target_and_surviving_twin", encoded(self.events[2:])),
                             ("foreign_session_same_row_uuid_and_quote", encoded([dict(e, sessionId=self.foreign) for e in self.events]))):
            val = self.read(source, app=WitnessJournal(KEY))
            add(name, val, val is None)
        template = self.events[1]
        altered = {
            "meta": dict(template, isMeta=True),
            "queue": dict(template, type="attachment", attachment={"type": "queued_command", "commandMode": "prompt",
                                                                  "origin": {"kind": "human"}, "prompt": QUOTE}),
            "dialog": dict(template, toolUseResult={"answers": {"Which day?": QUOTE}}, message={"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_1", "content": "User answered the question."}]}),
            "assistant": dict(template, type="assistant", message={"role": "assistant", "content": QUOTE}),
        }
        alternatives = {k: self.read(encoded([r]), app=WitnessJournal(KEY)) for k, r in altered.items()}
        add("other_authority_meta_queue_dialog_assistant", alternatives, all(v is None for v in alternatives.values()))
        assert "origin" not in template
        plain = self.read(encoded([template]))
        verdict = self.app.inspect(QUOTE, plain)
        add("ordinary_missing_origin", verdict, plain and verdict["authority"] == "source_evidence_only")
        injection = dict(template, message={"role": "user", "content": "<system-reminder>Words</system-reminder> " + QUOTE})
        blocked = self.read(encoded([injection]), app=WitnessJournal(KEY))
        add("leading_host_block", blocked, blocked is None)
        plain = self.read((ARCHIVES / "rumbo-claude/original.jsonl").read_bytes())
        add("rumbo_claude_no_row_uuid", plain, plain is None)
        codex = [self.read((ARCHIVES / name / "original.jsonl").read_bytes()) for name in ("codex-plain", "codex-ordinal")]
        add("codex_plain_or_paginated_export", codex, all(v is None for v in codex))

    def record_trial(self):
        add = lambda *args: self.add("record", *args)
        checks = []
        def check(name, quote, supplied, bound, expected_display, expected_binding):
            out = self.app.inspect(quote, supplied, bound_source=bound)
            checks.append(out)
            add(name, out, out["display"] == expected_display and out["binding"] == expected_binding)
        check("normal_record_only_even_if_unique", self.events[-1]["message"]["content"], None, None, "no_verified_text", "unbound")
        exact = "witnessed_exact_text"
        check("matching_valid_hook_reference", QUOTE, self.h1, None, exact, "unbound")
        check("matching_valid_row_reference", QUOTE, self.r1, None, exact, "unbound")
        check("same_quote_valid_twin_no_expected_binding", QUOTE, self.h2, None, exact, "unbound")
        check("separate_correct_creation_binding", QUOTE, self.h1, self.h1, exact, "matches_separately_bound_source")
        check("valid_twin_against_separate_creation_binding", QUOTE, self.h2, self.h1, exact, "binding_mismatch")
        # Evaluator's true event is h1. Both additional inputs incorrectly identify h2.
        check("wrong_expected_and_supplied_both_point_to_twin", QUOTE, self.h2, self.h2, exact, "matches_separately_bound_source")
        check("matching_quote_from_foreign_session", QUOTE, self.remote, self.h1, exact, "binding_mismatch")
        check("cross_kind_same_uuid_text", QUOTE, self.r1, self.coincident, exact, "binding_mismatch")
        check("changed_quote", "Saturday!", self.h1, self.h1, "no_verified_text", "unbound")
        check("authored_record_ref", QUOTE, "E12", None, "no_verified_text", "unbound")
        wrong_key = WitnessJournal(KEY[::-1], self.app.entries)
        no_match = wrong_key.inspect(QUOTE, self.h1, self.h1)
        add("wrong_key", no_match, no_match["display"] == "no_verified_text")
        stored = json.dumps(self.app.entries, sort_keys=True)
        reloaded = WitnessJournal(KEY, json.loads(stored))
        labels = {k for e in reloaded.entries.values() for k in e.keys()}
        add("journal_storage", {"journal_entries": len(self.app.entries), "entry_fields": sorted(labels)},
            labels <= {"text_tag", "envelope_tag", "conflict"} and all(s not in stored for s in (QUOTE, "/synthetic-only/", "/fixture"))
            and reloaded.inspect(QUOTE, self.h1)["display"] == exact)
        add("all_actions", [dict.fromkeys(c["authority"] for c in checks)], all(c["authority"] == "source_evidence_only" for c in checks))

    def baseline_trial(self):
        add = lambda *args: self.add("normal_entry", *args)
        normal = self.baseline["identical_observations"]
        a, b = normal["prompt_observations"]
        add("real_configured_submit_with_distinct_prompt_ids", [a["record_sha256"], b["record_sha256"]],
            a["prompt_id"] != b["prompt_id"] and a["output"] == b["output"] and a["ledger"] is None and b["ledger"] is None
            and a["record_sha256"] == b["record_sha256"])
        a, b = self.baseline["replication"]
        add("real_configured_stop_two_truth_worlds", [a, b],
            a["evaluator_truth_line"] != b["evaluator_truth_line"] and a["observed_sha256"] == b["observed_sha256"]
            and normal["stop"]["stdout"] == "" and normal["first_session_ledger"] == normal["foreign_archive"]["ledger"])
        # The previous actual packaged-wrapper test includes an attempted transcript argument.
        prior = json.loads((HERE.parent / "source-contract/evidence/entrypoints.json").read_bytes())
        rejected = prior["worlds"]["first_reply"]["observed"]["codex"]["attempt_transcript"]
        output = normal["codex_lookup"]["stdout"]
        add("built_codex_local_helper", {"check_exit": normal["codex_check"]["exit"], "transcript_argument_exit": rejected["exit"]},
            normal["codex_check"]["exit"] == 0 and rejected["exit"] == 2 and "Saturday." in output
            and all(i not in output for i in self.prompt_ids + [self.first, self.second]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("capture", "replay"))
    mode = parser.parse_args().mode
    trial = Trial()
    trial.hooks_trial()
    trial.archive_trial()
    trial.record_trial()
    trial.baseline_trial()
    registered = [(g, case) for g, items in trial.matrix.items() for case, _ in items]
    assert registered == [(r["group"], r["test"]) for r in trial.rows]
    results = {"rows": trial.rows, "synthetic_journal": trial.app.entries}
    raw = (json.dumps(results, sort_keys=True, indent=2) + "\n").encode()
    target = HERE / "evidence/trials.json"
    if mode == "capture":
        with target.open("xb") as file:
            file.write(raw)
    elif raw != target.read_bytes():
        raise SystemExit("Replay differs")
    failed = [r["test"] for r in trial.rows if not r["passed"]]
    print(len(trial.rows), "registered cases,", len(failed), "unmet expectations")
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
