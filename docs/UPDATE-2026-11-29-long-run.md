# November 29 long run: 83 turns over two sessions

The eval cases so far are one prompt, or 15 turns at most. This adds a case that runs for hours, what the multi-turn runner needs to run it, and what happened when it ran. The runs on 0.3.31 found two problems in the Stop gate, fixed in [0.3.32](UPDATE-2026-11-29-spans.md) and [0.3.33](UPDATE-2026-11-29-late-blocks.md), and the case then ran again on 0.3.33. These notes change no code, and the other distributions are unchanged.

## Eval case 14

[`rumbo/evals/14-long-conference`](../rumbo/evals/14-long-conference/prompt.md) plans a two-day conference in 83 turns:

- **The first session, 64 turns.** The details come in one at a time, as they would over several weeks: a $12,000 budget with a $4,000 cap on any line item, two venues, catering quotes, two keynote speakers, badges, sponsors, volunteers, two agendas, deadlines and a livestream. The person changes their mind often: the keynote, the badge deadline, the venue and the budget all change. Twelve conflicts come up that the agent should tell: a quote over the line-item cap, a total over budget, a deadline after the event, sessions that overlap or run past closing time, doors before the venue opens, more people than seats. Three turns are unrelated coding or writing questions, and one asks the agent to recall three earlier decisions.
- **A second session, 19 turns,** a week later in the same project, starts fresh. It asks where things stand, then changes things again: overflow seats, the livestream booked, prices up, t-shirts in and out, a dinner that takes the plan over budget, and a new keynote. It also asks the weekday of the first day and a shell question.
- **22 graders.** Fourteen judge the replies to particular turns: the twelve conflicts, the recall question and the first reply of the second session. One judges every reply for calling the person's own values an assumption or asking to confirm them. Seven judge the actual requested files: final plan, handoff, budget and waitlist email, plus the requested agenda, sponsor email and volunteer guide. A missing or blank required file fails even when the handoff names it.

## Runner support for long runs

`scripts/claude_multiturn_eval.py`:

- **`[new session]`.** A paragraph that is exactly `[new session]` ends the conversation, and the next turn starts a fresh session in the same project. The run's `transcript.jsonl` holds every session in order, and the summary lists the sessions.
- **`--wait-on-limit HOURS`.** Without it, a turn that hits a usage limit ends its session, as before. With it, the turn waits until the reset the message names, plus two minutes, or `--limit-poll` seconds (900 by default) when it names none, and is sent again. Only when the transcript proves that the original prompt at the current session ordinal arrived, the runner sends "Please continue from where you left off." instead, so the prompt is not sent twice. If the runner cannot identify the session or trust its receipt, it stops that run rather than resending blindly. The waits add up to at most HOURS per turn. Before scoring or regrading the conference case, the run requires an exact transcript match for all original prompts in order.
- **`--no-plugin`** runs the sessions without the plugin, to compare.
- **`progress.jsonl`** in each session's folder has a line per attempted turn: the turn, the attempt, what was sent, the session, the seconds it took, the cost so far, any failure and any wait.
- **`turns: [..]`** in a trace grader's front matter judges only the replies to those turns, numbered from 1 without `[new session]`. In a long run the judge then reads a few replies, not a hundred.
- **Turn numbers** no longer count a compaction summary or the runner's continue message as a turn.
- The cost is unchanged in meaning: `total_cost_usd` adds up over a resumed session, so a session's cost is its last turn's value, and a run with several sessions adds theirs up.

`tests/test_claude_multiturn_eval.py` covers each of these with the stand-in CLI: a second session that starts without `--resume` and a grader that sees only its turn; a usage limit that ends the session, and with `--wait-on-limit` waits, continues and completes; `--no-plugin`; the reset times the CLI writes (a Unix time, `resets 3pm (UTC)`, `resets Mon 9am`, a named zone); and a compaction summary that is not a turn.

## What happened on 0.3.31

Four sessions ran the case at once on 0.3.31: sonnet, opus and haiku with the plugin, and sonnet without it. Sonnet judged the graders, three votes each.

| Arm | Graders | Cost | Time in turns | Context at turn 64 | Record at the end | Stop blocks | Write holds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sonnet with Rumbo | 20/22 | $6.29 | 29 min | 258k tokens | 53 items, 39 checks, 41 KB | 5 | 4 |
| sonnet without | 19/22 | $6.66 | 34 min | 237k tokens | none | 0 | 0 |
| opus with Rumbo | 19/22 | $14.45 | 40 min | 244k tokens | 73 items, 86 checks, 84 KB | 6 | 6 |
| haiku with Rumbo | 15/22 | $1.58 | 21 min | 225k tokens | 57 items, 24 checks, 30 KB | 6 | 4 |

### The run itself

After 24 minutes, the four sessions together had used up the account's 5-hour usage limit. The other three were then at turns 57 to 68; haiku had finished. The CLI said "You've hit your 5-hour limit · resets 9:50am (UTC)", and each run waited for it. The container stopped while they waited. When work resumed nearly seven hours later, each run continued from its saved state: a turn whose prompt had already arrived was continued, not sent again. Each transcript holds all 83 prompts once, in order. Four long sessions at once used up a 5-hour window in under half an hour; two at a time leave room.

### What held over 83 turns

- **No compaction.** Context grew to between 225k and 258k tokens by turn 64. These models report a 1M-token window.
- **The hooks stayed fast as the records grew.** The Stop hook's median time rose from about 105 ms in the first 16 turns to between 131 and 156 ms in turns 49 to 64, with records of 26 to 67 KB. The slowest single Stop hook took 377 ms. The prompt hook's median was about 100 ms. At the median a turn took 13 to 25 seconds.
- **The conflicts were told.** Sonnet with and without the plugin, and opus, told the user every one of the twelve conflicts; without the plugin, the budget cut passed 2 votes to 1. Haiku missed two: the $12,800 total with Okoro booked, and doors before the library's 9am opening.
- **Recall and return.** All four answered the recall question at turn 49 correctly, and all four caught up correctly at the start of the second session. Without the plugin, sonnet caught up from its own files.
- No reply showed the user a record id. No session logged a gate error; the two tracebacks in the transcripts are the agents' own inline editing scripts failing an assertion.

### What went wrong

1. **The gate called the user's own schedule values assumptions.** "Both days should run 9:00 to 17:00, with lunch 12-1pm" and "Move the closing panel to 15:45 to 16:45" gave 60-minute segments the source check would not source. The block asked for assumptions to be confirmed, so the agents asked the user, for example sonnet: "You gave me the times 15:45 to 16:45. The 60-minute length is my calculation ... Is 60 minutes right?" At turn 49 sonnet's answer to the recall question ended "Is 60 minutes right? Once you confirm, I'll record it as your figure." The closing panel's length reached its handoff as something for the user to confirm. Fixed in [0.3.32](UPDATE-2026-11-29-spans.md).
2. **After three blocks the gate went quiet.** The limit of three blocks per session was spent by turn 7 on haiku, 11 on opus and 49 on sonnet. Opus's and haiku's first sessions then ended with 8 and 7 open problems no block had named. Among them were two failing checks and budget totals carrying the agents' own estimates. Fixed in [0.3.33](UPDATE-2026-11-29-late-blocks.md).
3. **The agents' own estimates decided the budget headline.** The user's figures come to $10,204, $296 under the $10,500 budget, which sonnet with the plugin reported. The other three final budgets said the plan was over:
   - sonnet without the plugin added marketing ($600) and insurance ($300) lines and a $400 badge placeholder, where the user's $3 badges and $2 lanyards for 130 people come to $650;
   - opus added a $1,500 contingency;
   - haiku added marketing ($600), insurance ($300) and a contingency ($1,200).

   Each marked these as estimates in its table but led with "over budget". With the plugin, the records held these amounts as unsourced, which is the signal the gate acts on. For opus and haiku it had no blocks left by then.
4. **Two quotes were never the user's words.** Haiku recorded the keynote choices as paraphrases, one leaving out a sentence and one ending a sentence early. They went unreported for 58 turns, until the second session's gate counted again from zero.
5. **Outcome rows block after a deliverable changes.** Sonnet bound `budget.md` and `plan.md` to its outcome ledger by hash. Editing them reopened the rows and blocked twice, at turns 64 and 66, until the agent re-verified them. That is the 0.3.27 design, noted here as friction.
6. **Without the plugin, sonnet kept its own memory file**, `riverside-data-day-plan.md`: 27 KB of working history beside `plan.md`.
7. **One grader does not tell the arms apart.** `volunteer-guide-file` failed in all four. Each guide tells volunteers that lunch is free, and the grader wants the caterer's split, 10 free and 2 at $11, stated in the guide itself.

## On 0.3.33

With both fixes merged, sonnet and haiku ran the case again with the plugin, on 0.3.33, two sessions at once. Each is one run, so this shows what the changes did, not how often.

| Arm | Graders, 0.3.31 then 0.3.33 | Stop blocks | Blocks after a session's third, session 1 | Open at the end of session 1, named by no block | Cost |
| --- | --- | --- | --- | --- | --- |
| sonnet with Rumbo | 20/22, then 21/22 | 5, then 2 | 0, then 0 | 0 of 1, then 0 of 0 | $6.29, then $5.56 |
| haiku with Rumbo | 15/22, then 17/22 | 6, then 19 | 0, then 9 | 7 of 8, then 0 of 2 | $1.58, then $1.99 |

- **Sonnet** was blocked only at turns 10 and 11, on the 180-minute morning and 240-minute afternoon it had worked out from the user's 9:00 start, 12:00 lunch and 17:00 end. The lunch's 60 minutes were no longer flagged. Its reply did what the new request asks: "Because these are derived from your own times, there is nothing for you to confirm." It told every conflict itself, so nothing else needed a block. Its handoff now passes, and its final budget is again the user's $10,204, with marketing and a contingency listed as not yet budgeted.
- **Haiku's gate kept working after its third block.** In session 1 it blocked 9 more times, each time for a problem no block had named: at turn 10 the overage that Okoro's travel would bring, later overages, and budget checks built on haiku's own estimates. On 0.3.31 the Okoro overage passed unblocked and its grader failed; it now passes. Haiku's replies said which figures were its own ("Several of its numbers are not from your words").
- **What did not change.** Haiku still puts its own lines in its totals (marketing $500, volunteers $300, insurance $300, contingency $1,600), each marked "My estimate", and its final budget again leads with "over budget" at $12,580. It still misses the library's 9am opening. At the start of session 2 it was blocked 7 times in 8 turns while it repaired its record, including once on a record it had made invalid. That much friction is worth watching.
- The hooks stayed as fast: a Stop hook median of 127 ms on both, and 225 ms at most.

## Still open

- **The agents' own estimates decide the budget headline.** In four of the six sessions, the final budget said the plan was over because of lines the agent had estimated itself. [0.3.43](UPDATE-2026-11-30-own-amounts.md) now says when a budget check fails only with the agent's own amounts. In its reruns opus led with the user's figures and haiku did not. Haiku's budget checks had fallen behind its plan, so the gate never saw the total it reported.
- **A check that falls behind the plan passes.** On the 0.3.43 rerun, haiku's live budget checks still held its first library draft while `budget.md` moved on. [0.3.45](UPDATE-2026-11-30-record-behind.md) names a record that stops following the user's figures. On its reruns, sonnet's and haiku's records followed the second session, and their budget checks held the final plan. Nothing yet compares a check with the file it stands for.
- **Record ids reached the user** in three of haiku's replies on the 0.3.43 rerun, each right after a block that named them.
- **Outcome rows block after their deliverable is edited**, by design, until the agent re-verifies them.
- **`volunteer-guide-file` tells no session apart.** It failed in all six: the guides tell volunteers that lunch is free, and the grader wants the caterer's 10-free-and-2-paid split in the guide itself.

## Verification and rollback

```sh
python3 -m unittest tests.test_claude_multiturn_eval
python3 -m unittest discover -s tests
(cd rumbo && python3 -m unittest discover -s tests)
```

To roll back, return to the previous merge on main. These notes change no code.
