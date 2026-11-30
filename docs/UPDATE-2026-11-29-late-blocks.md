# November 29 Claude adapter 0.3.33: new problems still get a block

The Stop gate blocks at most three times per session while problems remain, and its count resets only once every problem is gone. In short sessions that limit keeps the agent from looping on a problem it cannot settle. [Eval case 14](UPDATE-2026-11-29-long-run.md) is 64 turns in its first session. There the three blocks went early, on assumed values that stayed open, and the gate passed every later stop, including stops with conflicts no block had named. This release keeps the limit for problems already named and gives each new one a block.

## Distribution identities

- The Claude adapter is **0.3.33**.
- The Python engine **0.3.6**, the OpenAI portable and Codex local adapters **0.3.8** and the Sites candidate **0.1.3** are unchanged. The Codex local package bundles this source tree's `rumbo/scripts/record.py`, so a package built from here carries this code under its own unchanged version.

## What the long run showed

On 0.3.31, haiku's three blocks went at turns 5, 6 and 7, and opus's at 6, 9 and 11. Sonnet's went at 20, 28 and 49. Its fourth, an outcome block at turn 64, means its count had reset: at some stop after turn 49 it had no problem open. Haiku and opus had no block after their third in the first session. Read with 0.3.31's own checks, the records and transcripts at the end of the first session held:

| Model | Problems open at the end of session 1 | Named by no block |
| --- | --- | --- |
| sonnet | 1 | 0 |
| opus | 8 | 8 |
| haiku | 8 | 7 |

Opus's 8 include two failing checks, a room headcount over 120 and a livestream deadline 4 days after the room-layout deadline, and budget checks carrying a $1,500 contingency that was its own estimate. Haiku's 7 include a budget check with its own insurance ($300) and contingency ($1,200) estimates, and two item quotes that were never the user's words. These were paraphrases, one leaving out a sentence and one ending a sentence early. They surfaced only when the second session's gate counted again from zero, 58 turns later. Both models' final budgets then reported a plan over the $10,500 budget that the user's own figures kept under it.

## What changed

- **A problem no block has named still gets one.** Once a session's three blocks are spent, a stop that is not right after a block (`stop_hook_active` false) blocks again for each problem that the reply does not state and no block in the session has named, and names only those problems. A stop right after a block never gets one, so the agent answers each new problem once and cannot loop.
- **A problem is known by what it is about and what is wrong with it**: `C3 FAIL`, `C21 UNSOURCED`, `items[2].quote UNVERIFIED`, `OUTCOME O1 STALE_EVIDENCE`. New wording of the same problem, such as a check whose total changed but still fails, is not new. A check that goes from unsourced to failing is.
- **A problem that is gone leaves the named set**, so a conflict that is settled and comes back is new again. This holds at a stop that blocks and at one that passes because the reply states every problem still open (found in review). When every problem is gone the count resets, as before.
- The three blocks for problems already named, their short repeat text, and the separate limit for ledger problems are unchanged.

## Evidence

- `rumbo/tests/test_late_blocks.py` holds 7 tests. They cover:
  - after three blocks, a still-open problem gets no fourth, and a new conflict gets one block naming only it;
  - never right after a block;
  - a conflict settled with the user's figure and then reopened is new again, also when it was settled at a stop whose reply stated the rest;
  - a new problem the reply states needs no block;
  - the count still resets once every problem is gone;
  - how a problem is keyed.
- On 0.3.32 five of them fail; the two that pin the old limit pass on both.
- Both suites pass.

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to the 0.3.32 merge on main. The new `.named` and `.ledger-named` markers are per session and are ignored by earlier versions.
