# November 29 long run: 83 turns over two sessions

The eval cases so far are one prompt, or 15 turns at most. This adds a case that runs for hours, and what the multi-turn runner needs to run it. No adapter code changes: the Claude adapter is still **0.3.31**, and the other distributions are unchanged.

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

## Verification and rollback

```sh
python3 -m unittest tests.test_claude_multiturn_eval
python3 -m unittest discover -s tests
(cd rumbo && python3 -m unittest discover -s tests)
```

To roll back, return to the previous merge on main. Nothing in the plugin changes.
