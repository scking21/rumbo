"""Authored inputs. Rows enumerate worlds 000, 001, ..., 111 (first three questions).

Each question has a proposed effort price in the same utility units as the action
losses. The fourth question can group worlds differently. Each loss vector lists
all three next actions, in order. Model counts and evaluator counts are separate.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Brief:
    name: str
    task: str
    actions: tuple
    questions: tuple
    fourth_yes: tuple
    losses: tuple
    estimated_counts: tuple
    heldout_counts: tuple

    def yes(self, world, question):
        if question == 3:
            return int(world in self.fourth_yes)
        return (world >> (2 - question)) & 1


# Pilot uses other actions and question text. It is excluded from all test totals.
PILOT = Brief(
    "workshop-room", "Reserve a format for the planning workshop.",
    ("open table", "facilitated breakout", "remote session"),
    (("Are people joining remotely?", .24), ("Are breakouts required?", .37),
     ("Do you need printed name cards?", .18), ("Will everyone work in one room?", .52)),
    (0, 1, 2, 3),
    ((0, 2, 5), (0, 1, 4), (4, 0, 5), (3, 0, 4),
     (5, 3, 0), (5, 4, 0), (4, 0, 2), (4, 1, 0)),
    (5, 3, 4, 2, 2, 1, 2, 1), (3, 4, 2, 1, 4, 2, 2, 2),
)


TEST = (
    Brief(
        "booklet", "Choose the next proof to prepare for the booklet.",
        ("screen proof", "folded dummy", "color proof"),
        (("Is portrait orientation preferred?", .12), ("Does the fold sequence need checking?", .32),
         ("Does color matching matter for this round?", .46), ("Is appearance the only approval gate?", .75)),
        (1, 5),
        ((0, 2, 2), (5, 4, 0), (4, 0, 2), (6, 0, 2),
         (0, 2, 2), (5, 4, 0), (4, 0, 2), (6, 0, 2)),
        (6, 1, 2, 1, 6, 1, 2, 1), (4, 3, 2, 1, 4, 3, 2, 1),
    ),
    Brief(
        "audio-archive", "Choose the first deliverable for an interview archive.",
        ("speaker index", "verbatim transcript", "time-coded captions"),
        (("Must the words stay synchronized to playback?", .25), ("Is a searchable quotation needed?", .24),
         ("Are there multiple speakers?", .15), ("Are speaker changes the only passage markers needed?", .32)),
        (1, 5),
        ((0, 1, 4), (0, 2, 5), (4, 0, 2), (2, 0, 2),
         (3, 1, 0), (0, 2, 1), (6, 3, 0), (6, 2, 0)),
        (4, 3, 2, 4, 2, 1, 3, 1), (2, 3, 4, 5, 2, 1, 2, 1),
    ),
    Brief(
        "volunteer-roster", "Choose how to prepare the next volunteer roster.",
        ("repeat last rota", "build an availability grid", "arrange role-specific cover"),
        (("Have people's hours changed?", .29), ("Is role-specific cover required?", .43),
         ("Do people want last month's color key?", .10), ("Can the old rota be reused without replacements?", .85)),
        (0, 1),
        ((0, 2, 4), (0, 2, 4), (7, 4, 0), (7, 4, 0),
         (4, 0, 3), (4, 0, 3), (8, 1, 0), (8, 1, 0)),
        (6, 5, 1, 1, 3, 2, 1, 1), (5, 3, 1, 1, 3, 1, 4, 2),
    ),
    Brief(
        "class-kit", "Choose what to prepare first for an unfamiliar class.",
        ("worked example", "practice set", "facilitator notes"),
        (("Will a facilitator lead the session?", .50), ("Have the learners tried the method?", .31),
         ("Is independent practice due?", .23), ("Is this a first demonstration for the group?", .29)),
        (0, 4),
        ((0, 3, 4), (1, 0, 3), (1, 0, 3), (3, 0, 4),
         (2, 5, 0), (0, 2, 1), (2, 2, 0), (3, 0, 2)),
        (3, 2, 2, 4, 3, 1, 3, 2), (4, 2, 2, 4, 1, 1, 5, 1),
    ),
    Brief(
        "survey-export", "Choose a file to make for the survey review.",
        ("row-level extract", "coded cross-tab", "written theme digest"),
        (("Do you need anonymous row identifiers?", .12), ("Will you compare groups?", .30),
         ("Are open responses central to the review?", .36), ("Will the team do its own recoding?", .48)),
        (0, 4, 5, 6),
        ((0, 2, 3), (2, 3, 0), (4, 0, 3), (3, 0, 2),
         (0, 4, 4), (0, 3, 2), (0, 1, 4), (3, 0, 1)),
        (5, 2, 3, 1, 4, 2, 1, 2), (3, 2, 6, 1, 2, 1, 2, 3),
    ),
    Brief(
        "route-review", "Choose a draft for an accessibility route review.",
        ("annotated map", "photo sequence", "turn-by-turn text"),
        (("Will the draft use the venue's color palette?", .10), ("Does the reviewer need visual landmarks?", .24),
         ("Is text-only navigation required?", .31), ("Will the route be reviewed without spatial graphics?", .49)),
        (1, 3, 5, 7),
        ((0, 3, 2), (6, 5, 0), (2, 0, 3), (6, 4, 0),
         (0, 3, 2), (6, 5, 0), (2, 0, 3), (6, 4, 0)),
        (4, 2, 3, 1, 4, 2, 3, 1), (2, 3, 3, 1, 2, 5, 2, 2),
    ),
)
