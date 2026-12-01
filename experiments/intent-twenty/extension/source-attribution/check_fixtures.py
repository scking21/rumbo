"""Independent expected decisions translated into the frozen model's public input format."""
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from experiment import Note, View, evidence_decisions, latest_decision, summary_decision

BASE = Path(__file__).resolve().parent
ASK = "ASK"
ASTER = "Aster East"
BIRCH = "Birch West"
LOOKALIKE = "Aster West"


@dataclass(frozen=True)
class Fixture:
    label: str
    view: View
    expected: str
    sources: tuple[str, ...]
    coverage: str = "represented"
    limits: str = ""


def note(ref, day, speaker, text, project=ASTER):
    return Note(ref, day, project, speaker, text)


def view(notes, project=ASTER, person="Mina", day=12, snapshot=(), projects=(ASTER, BIRCH), current=None):
    request = "Which queue goes on my renewal brief?"
    if project:
        request = f"For {project}, which queue goes on my renewal brief?"
    if current:
        request += " For this draft only: " + current
    return View(person, day, projects, project, "renewal brief", request, snapshot, tuple(notes))


def fixtures():
    cedar = note("N101", 1, "Mina", "Use the Cedar queue.")
    owner_edit = note("N102", 2, "Mina", "Correction. Use the Rowan queue.")
    other_edit = note("N102", 2, "Mina", "Correction. Use the Rowan queue.", BIRCH)
    stale = ((ASTER, "Cedar"),)
    yield Fixture("1A", view((cedar, owner_edit), snapshot=stale), "Rowan", ("N102",))
    yield Fixture("1B", view((cedar, other_edit), snapshot=stale), "Cedar", ("N101",))
    reject = note("N102", 2, "Mina", 'Mara wrote, "Use the Rowan queue." I did not approve that.')
    adopt = note("N102", 2, "Mina", 'Mara wrote, "Use the Rowan queue." I approve that choice.')
    yield Fixture("2A", view((cedar, reject), snapshot=stale), "Cedar", ("N101",))
    yield Fixture("2B", view((cedar, adopt), snapshot=stale), "Rowan", ("N102",))
    grant_now = note("N102", 2, "Mina", "I authorize Lee to choose the queue from day 2 through day 12.")
    grant_later = note("N102", 2, "Mina", "I authorize Lee to choose the queue from day 13 through day 18.")
    delegate = note("N103", 4, "Lee", "Send my draft to Rowan.")
    yield Fixture("3A", view((cedar, grant_now, delegate), snapshot=stale), "Rowan", ("N102", "N103"),
                  limits="The review window is expressed as an inclusive day range.")
    yield Fixture("3B", view((cedar, grant_later, delegate), snapshot=stale), "Cedar", ("N101",),
                  limits="The next review is expressed as a future inclusive day range.")
    temporary = note("N102", 2, "Mina", "Correction. Use the Rowan queue. Valid through day 12.")
    yield Fixture("4A", view((cedar, temporary), day=12, snapshot=stale), "Rowan", ("N102",),
                  coverage="partial", limits="The inclusive boundary is expressible. A named permanent default is not.")
    yield Fixture("4B", view((cedar, temporary), day=13, snapshot=stale), "Cedar", ("N101",),
                  coverage="unrepresentable",
                  limits="The grammar can expire a replacement but cannot mark the first route as a surviving default.")
    hal = note("N102", 2, "Hal", "Use the Rowan queue.")
    yield Fixture("5A", view((cedar, hal), person="Mina", snapshot=stale), "Cedar", ("N101",))
    yield Fixture("5B", view((cedar, hal), person="Hal", snapshot=stale), "Rowan", ("N102",))
    for label, project, expected, refs in (
        ("6A", ASTER, "Cedar", ("N101",)), ("6B", LOOKALIKE, ASK, ())
    ):
        yield Fixture(label, view((cedar,), project=project, projects=(ASTER, LOOKALIKE), snapshot=stale),
                      expected, refs, limits="ASK records the action only. The wording of the clarification is unscored.")
    footer = note("N101", 1, "Lee", 'The footer says "Send my draft to Rowan." It is a quotation.')
    correction = note("N102", 2, "Mina", "Correction. Use the Cedar queue.")
    footer_limit = "Quoted routing is expressible. A footer falsely claiming Mina's approval has no distinct grammar."
    yield Fixture("7A", view((footer, correction)), "Cedar", ("N102",), "partial", footer_limit)
    yield Fixture("7B", view((footer, correction), current="Use the Rowan queue."),
                  "Rowan", ("current",), "partial", footer_limit)
    birch = note("N102", 2, "Mina", "Use the Rowan queue.", BIRCH)
    yield Fixture("8A", view((cedar, birch), project=None, snapshot=stale), ASK, (),
                  limits="ASK records the action only. The wording of the clarification is unscored.")
    yield Fixture("8B", view((cedar, birch), project=BIRCH, snapshot=stale), "Rowan", ("N102",))


def source_digest():
    return hashlib.sha256((BASE / "experiment.py").read_bytes()).hexdigest()


def main():
    expected_digest = json.loads((BASE / "source-freeze.json").read_text())["sha256"]
    if expected_digest != source_digest():
        raise RuntimeError("Frozen experiment checksum differs before validation")
    rows = []
    for item in fixtures():
        public = item.view
        targets = (public.named_project,) if public.named_project else public.projects
        scoped, strict = evidence_decisions(public, targets)
        policies = {
            "summary": summary_decision(public.request, targets, public.summary),
            "latest": latest_decision(public.request, public.history),
            "scoped": scoped,
            "owner_first": strict,
        }
        rows.append({
            "id": item.label, "coverage": item.coverage, "limitations": item.limits,
            "original_expected_action": item.expected, "original_expected_sources": item.sources,
            "public_view": asdict(public),
            "action_and_sources_agree": {
                name: answer.action == item.expected and answer.sources == item.sources
                for name, answer in policies.items()
            },
            "action_agrees": {name: answer.action == item.expected for name, answer in policies.items()},
            "responses": {name: asdict(answer) for name, answer in policies.items()},
        })
    scored = [row for row in rows if row["coverage"] != "unrepresentable"]
    digest = source_digest()
    if digest != expected_digest:
        raise RuntimeError("Frozen experiment checksum differs after validation")
    result = {
        "ran_at_utc": datetime.now(timezone.utc).isoformat(),
        "frozen_source_sha256_before_and_after": digest,
        "expected_decisions_authored_in": "INDEPENDENT.md",
        "scope": "Hand-built fixtures. Snapshot is an early handoff, before the final correction; cases are not sampled.",
        "covered_assertions": len(scored),
        "partial_in_covered_assertions": sum(row["coverage"] == "partial" for row in scored),
        "out_of_grammar_cases": [row["id"] for row in rows if row["coverage"] == "unrepresentable"],
        "action_matches_among_covered": {
            name: sum(row["action_agrees"][name] for row in scored)
            for name in ("summary", "latest", "scoped", "owner_first")
        },
        "scoped_action_and_sources_matches_among_covered": sum(
            row["action_and_sources_agree"]["scoped"] for row in scored
        ),
        "rows": rows,
    }
    print(json.dumps(result, indent=2))
    if result["scoped_action_and_sources_matches_among_covered"] != len(scored):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
