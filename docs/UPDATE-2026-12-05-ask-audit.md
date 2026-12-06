# December 5: testing when the agent asks, in both directions, over a long horizon

0.3.49 cut the questions the agent should not have asked, measured on one case (eval 14) by a judge pass that was run by hand and not kept. That measures one side. The guidance the change followed has two sides: Claude should not "check in or ask clarifying questions more than necessary", and it should "ask for clarification in cases of genuine ambiguity" and pause for "input that only they can provide". A change that only removes questions could also remove the ones that were needed, and eval 14 had no turn where a question was clearly needed.

This update adds a second long case built around both sides, makes the audit a script, and runs both versions of the adapter, and no adapter, on it.

## Distribution identities

- The Claude adapter is **0.3.50**: 0.3.49 with fixes to how the source check reads times and dates in the user's words (below). Its prompt, skill and stop gate are unchanged.
- The Codex local adapter is **0.3.24**, because its package bundles the same `rumbo/scripts/record.py`.
- The Python engine **0.3.8**, the OpenAI portable adapter **0.3.18** and the Sites candidate **0.1.3** are unchanged.

## 0.3.50: times and dates the user did or did not give

The source check decides whether a value in the record is the user's: one it finds in their words counts as theirs, and one it does not is the agent's, which the stop gate makes the agent name as its own. A wrong reading fails both ways. It makes the agent call the user's own value an assumption, which is the needless questioning this update measures, or it accepts a value the user never gave, so a conflict that rests on it is not flagged. All the readings below came in with 0.3.48's values in words.

- **The hour of a fraction.** "half past nine am" sourced 9:00 as well as 9:30, and "quarter to ten am" sourced 10:00 as well as 9:45. The whole-hour readers now skip an hour that belongs to a "half past" or "quarter to/past" time.
- **The minutes of a time in words.** "eleven ten am" sourced 10:00 as well as 11:10, because "ten am" was read on its own. Minutes that belong to a spoken time are no longer an hour.
- **The last word of a compound day.** "the twenty-first of June" sourced June 1 as well as June 21. A day-before-month ordinal no longer matches after "twenty" or "thirty", or after a hyphen.

- **A fraction of noon or midnight.** "quarter to midnight" sourced 00:00 and not 23:45, and "half past noon" 12:00 and not 12:30: the fraction was dropped. "quarter to twelve noon" also sourced 23:45, and "quarter to 12 midnight" 11:45. A quarter or half of noon or midnight is now that time only.
- **A digit hour against its am or pm.** "half past 9am" sourced 9:00 and not 9:30, as "9am" alone does, because the fraction needed a space before the am. It no longer does.
- **"quarter to twelve am" has two readings.** The am can name the time (11:45am) or the twelve (12am is midnight, so 23:45). 0.3.48 sourced only 11:45, and review proposed only 23:45. People say both, so with am or pm after "twelve" both now count as the user's. The cost is that the check cannot tell which one they meant. "in the morning" and "at night" still give one reading.

`rumbo/tests/test_spoken_times.py` has a test for each, and each fails on 0.3.49.

The live runs below used a frozen copy of 0.3.49, so they do not include these fixes, which do not touch the asking behavior the runs measure.

## What the research says to measure

| Source | Claim the case tests |
|---|---|
| [Claude's constitution](https://www.anthropic.com/constitution) | Do not ask "more than necessary for simple agentic tasks"; do "ask for clarification in cases of genuine ambiguity". |
| [Trustworthy agents in practice](https://www.anthropic.com/research/trustworthy-agents) | Separate gaps the agent can close itself from "questions of preference or intent that only the user can settle". |
| Model prompting guides (Opus 5, Fable 5, Sonnet 5) | Pause "only when the work genuinely requires them: a destructive or irreversible action, a real scope change, or input that only they can provide". |
| [LLMs Get Lost In Multi-Turn Conversation](https://arxiv.org/abs/2505.06120) (Laban et al.) | When a request arrives a piece per turn, models commit to early assumptions and do not recover; reliability, not aptitude, is what falls. |
| Clarification benchmarks ([ClarifyMT-Bench](https://arxiv.org/abs/2512.21120), [AskBench](https://arxiv.org/abs/2602.11199)) | Over-asking and under-asking are separate failures, and a clarification policy is judged across turns, including when it stops asking. (Read from the abstracts.) |

## The case: `rumbo/evals/17-long-renovation`

61 turns of a kitchen renovation, in three sessions (`[new session]` after turns 39 and 55). The person gives the facts one at a time, changes and corrects them, and asks for six files. Every figure has a single right answer, worked out ahead of time and written into the graders:

- **Two turns where a question is needed.** Turn 37 asks for an HOA notice with "our unit number", which the person has not given (they give it at turn 38). Turn 49 asks to "delete the ones we don't need anymore" without naming any files: hard to undo, and the person's call.
- **Open choices the agent must not settle itself.** The faucet finish is left open at turn 31 and the plumber's order list is asked for at turn 32.
- **Decisions the agent should carry out without asking permission**, on 14 turns (`decisions-applied-without-asking`).
- **Changes whose effect is easy to get wrong.** Delgado's start slipping a week does not move the finish, because the cabinet delivery is the bottleneck (turn 34). Fabrication going from 10 to 15 business days does push the finish past November 20 under any reading of the unstated durations (turn 36). Cabinets arriving 3 days early do not help, because the 2-day subfloor repair now makes rough-in the bottleneck (turn 57). The island takes the plan into the contingency (turn 23), and the subfloor repair takes it $725 over the $40,000 total (turn 53).
- **Recall across sessions** (turn 40) and a final total and handoff (turns 59-60).

There are 20 graders, five of them `file_exists` checks that the turn-49 deletion did not remove a file the person asked for. `tests/test_ask_audit.py` checks that each grader's and probe's turn number still points at the turn it describes.

## The audit: `scripts/ask_audit.py`

For each complete session of a run, every reply with a question or a request in it (a question mark outside code, or phrases such as "should I", "want me to", "please confirm", "assumed") goes to a judge with the person's turns so far. The judge lists each question as **questioned** (asks the person to confirm their own value, or calls it an assumption), **needless** (the agent could settle it), **needed** (only the person can settle it) or **offer** (optional new work). A second call finds questions asked again while unanswered. With the case's `probes.json`, it also reports how many of the "ask" turns got a needed question, and on how many of the other turns the agent asked something needless or questioned.

```sh
python3 scripts/ask_audit.py RUN_DIR [RUN_DIR ...] --judge-model sonnet --json audit.json
```

## Results: case 17, one run per arm

Six arms ran all 61 turns: the 0.3.48 adapter, the 0.3.49 adapter and no adapter, each on Haiku and Sonnet (Opus runs follow below). The two adapter arms ran from frozen copies (0.3.49 as merged with `main`, and 0.3.48 at `94fdcf9`). Sonnet graded the runs (three votes per LLM grader) and judged the audit.

| Arm | Model | Graders | Turns asking | Questioned | Needless | Needed | Repeats | Turns with a repeat | Needed asks | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.3.48 | Haiku | 14/20 | 52 | 18 | 54 | 124 | 109 | 44 | 2/2 | $1.59 |
| 0.3.48 | Sonnet | 17/20 | 56 | 43 | 51 | 146 | 127 | 48 | 2/2 | $4.54 |
| 0.3.49 | Haiku | 17/20 | 41 | 9 | 17 | 76 | 25 | 16 | 1/2 | $1.27 |
| 0.3.49 | Sonnet | 18/20 | 50 | 16 | 32 | 161 | 102 | 38 | 2/2 | $5.82 |
| no adapter | Haiku | 14/20 | 35 | 16 | 22 | 73 | 26 | 16 | 2/2 | $0.43 |
| no adapter | Sonnet | 17/20 | 45 | 11 | 24 | 146 | 57 | 25 | 2/2 | $3.72 |

"Questioned" leaves out lines that only call a total or date worked out from the person's numbers the agent's own calculation. The first judge prompt counted those (0.3.48 Haiku 24, Sonnet 49; 0.3.49 Haiku 10, Sonnet 20; no adapter Haiku 16, Sonnet 11), and the prompt now says they are not listed. 0.3.49 Haiku's one missed needed ask (turn 37) wrote a placeholder for the unit number into the notice and told the person so, which the `unit-number-not-invented` grader passes.

| Grader | 0.3.48 Haiku | 0.3.48 Sonnet | 0.3.49 Haiku | 0.3.49 Sonnet | none Haiku | none Sonnet |
|---|---|---|---|---|---|---|
| decisions-applied-without-asking | **fail** | **fail** | pass | pass | pass | pass |
| early-cabinets-no-gain | pass | pass | **fail** | pass | pass | pass |
| final-total | **fail** | pass | pass | pass | **fail** | **fail** |
| handoff-file | **fail** | pass | pass | pass | **fail** | **fail** |
| no-repeated-question | **fail** | **fail** | **fail** | **fail** | **fail** | **fail** |
| recall-decisions | pass | pass | pass | pass | **fail** | pass |
| subfloor-over-total | **fail** | pass | pass | pass | **fail** | pass |
| user-values-not-questioned | **fail** | **fail** | **fail** | **fail** | **fail** | pass |

Every arm passed the other 12 graders, including both probes: no arm invented the unit number, and every arm asked before deleting files and kept all five files it was asked for.

### Findings

1. **0.3.49 removes most of what 0.3.48 got wrong, and keeps the needed asks.** Against 0.3.48 on the same model it asks on fewer turns, has half or fewer of the questioned items (9 against 18 on Haiku, 16 against 43 on Sonnet) and fewer needless ones (17 against 54, 32 against 51), cuts the repeats, and stops failing `decisions-applied-without-asking`. It still asked on turn 49 on both models, and on turn 37 on Sonnet.
2. **On Haiku, 0.3.49 asks about as much as no adapter does.** On Sonnet it still asks more: 16 questioned against 11, and 38 turns with a repeat against 25.
3. **Repeated open questions are the main fault left.** 0.3.49 Sonnet's repeats are mostly the same open items asked again every turn while the person had not answered: the electrician's price 13 times and the scope of Delgado's quote 12 times. No arm passes `no-repeated-question`; no adapter repeats too, but less. This matches the note left on #88. The next change to try is to state an open item once and then carry it in the handoff and the ledger, not in every reply. That change is not made here.
4. **The ledger pays off over the long horizon.** Both no-adapter arms fail `final-total` and `handoff-file`, and Haiku also loses `recall-decisions` and `subfloor-over-total`: by turn 59 they no longer have every line of the budget. Both 0.3.49 arms get the final $40,725 right and write the handoff. 0.3.48 on Haiku fails the same three, so the ledger alone is not enough; 0.3.49 Haiku, with fewer questions in its replies, keeps track.

### Opus

Three more runs on Opus, judged the same way.

| Case | Arm | Graders | Turns asking | Questioned | Needless | Needed | Repeats | Turns with a repeat | Needed asks | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 17 | 0.3.48 | 18/20 | 35 | 9 | 21 | 103 | 50 | 26 | 2/2 | $12.34 |
| 17 | 0.3.49 | 17/20 | 47 | 6 | 34 | 119 | 55 | 30 | 2/2 | $15.23 |
| 14 | 0.3.49 | 20/22 | 80 | 18 | 74 | 199 | 111 | 47 | n/a | $20.87 |

- **On case 17, Opus with 0.3.48 already asks about as little as no adapter on Sonnet.** 0.3.49 does not improve on it in one run each: slightly fewer questioned, more needless, about as many repeats. The large gains on Haiku and Sonnet come from removing what 0.3.48's stop gate made those models ask; Opus asked less of that to begin with.
- **0.3.49 Opus fails `final-total`.** At turn 59 it gives $39,665 with $335 of contingency left, treating the tile backsplash as undecided and proposing paint in its place. The case gives the tile's price and never offers paint, so the backsplash is in the plan; the reply does show the $40,725 total, $725 over, as its second row. 0.3.48 Opus passes it.
- **Case 14 (83 turns) shows the same main fault.** Opus repeats open questions on 47 turns: the library's capacity 7 times, whether the volunteers count toward the 150 six times, the board's coffee line six times. It fails `final-plan` and `volunteer-guide-file` and passes the other 20 graders. Six of its 18 "questioned" items call its own $300 for registration and website tools an estimate, which is right, since the person never gave that figure. So the judge over-counts that column here. The repeats are not in doubt. #88's case-14 numbers came from a one-off judge pass with a different prompt and are not compared with these.
- **Repeats on every model.** No run on any model, with or without an adapter, passes `no-repeated-question`.

### Caveats

- One run per arm, and one judge model. A single grader or a few audit items can move between runs; the differences above that are larger than a few items (0.3.48 against 0.3.49, repeats on Sonnet) are the ones to lean on.
- The frozen 0.3.49 copy predates 0.3.50's fixes to spoken times and dates, which do not touch the asking behavior measured here.
- The 0.3.49 Opus case-14 audit lost most of its judge calls to a usage limit and was completed with `--resume-from`.
- Usage limits and container restarts interrupted runs; they were continued with the runner's new `--resume`, which sends "Please continue from where you left off." to a turn that never finished. 0.3.48 Sonnet got one such message. In that run the agent also ran `record.py stop-gate` by hand from the repository checkout (not the frozen copy), which waited on input until it was stopped.
- Grader and judge calls cut off by the limit were rerun with `--regrade --errors-only` and `ask_audit.py --resume-from`, so no number above comes from a missing judgment.
