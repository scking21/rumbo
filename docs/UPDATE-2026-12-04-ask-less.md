# December 4 Claude adapter 0.3.49: ask only what only the user can settle

Rumbo's gate told the agent to ask. When the source check could not find a value in the user's words, the gate held the turn until the reply named the value as an assumption or asked about it. The block's wording added "ask the user to confirm them". Live sessions read that as a standing request: they asked the user to confirm the user's own values, the agent's own arithmetic, and permission to make edits the user had already decided on, often on the same line turn after turn.

0.3.49 changes what the gate asks for and adds one line of guidance on every turn. In hour-long live sessions of eval 14 (83 turns, two sessions), questions that should not have been asked fell from 45 to 2 on Sonnet, and from 24 and 36 to 7 and 2 on Haiku, with no loss in the graded task results.

## Distribution identities

- The Claude adapter is **0.3.49**.
- The original evaluation branch used Python engine **0.3.6** and Codex local adapter **0.3.20**. On the integration branch, the Codex local adapter is **0.3.23** because it bundles the revised shared commitments runtime. Python engine **0.3.8**, OpenAI portable adapter **0.3.18**, and Sites candidate **0.1.3** are unchanged by this integration. This identifies source and package versions, not a host installation or public release.

## What Anthropic has published

| Source | What it says that bears on Rumbo |
|---|---|
| [Claude's constitution](https://www.anthropic.com/constitution), "Balancing helpfulness with other values" | "Unhelpfulness is never trivially 'safe'." A thoughtful senior Anthropic employee would be unhappy if Claude "checks in or asks clarifying questions more than necessary for simple agentic tasks", or "adds excessive warnings, disclaimers, or caveats that aren't necessary or useful". |
| Constitution, "What constitutes genuine helpfulness" | Read requests "neither too literally nor too liberally"; "ask for clarification in cases of genuine ambiguity", but do not "make too many of its own assumptions about what the user 'really' wants". |
| [Trustworthy agents in practice](https://www.anthropic.com/research/trustworthy-agents) (April 2026) | An agent "that stops at every possible question will give up most of the autonomy that makes it useful". It separates gaps the agent can close itself from "questions of preference or intent that only the user can settle". |
| [Measuring agent autonomy](https://www.anthropic.com/research/measuring-agent-autonomy) (February 2026) | Over 500,000 Claude Code sessions, Claude asks for clarification more than twice as often on the most complex tasks; "it may ask unnecessary questions". |
| [Prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices) | Give the reason with the instruction: "Claude can generalize from the explanation." Soften aggressive language, which causes overtriggering on recent models. |
| Model prompting guides (Opus 5, Fable 5, Sonnet 5) | "Check in only when different readings of the request would lead to materially different work." "Pause for the user only when the work genuinely requires them: a destructive or irreversible action, a real scope change, or input that only they can provide." |

Rumbo is a gate, and its words become the agent's next instruction. Three places pushed toward overcaution: the gate's wording, what the gate keeps open (a value it cannot source stays `UNSOURCED` turn after turn), and the skill, which the agent reads once, around the second turn, and never reloaded after a new session started.

## What changed

- **The prompt hook gives the ask guidance on every turn.** After the record's closing marker, `show` prints one line: ask the user only what only they can settle (a conflict between their values, a choice they have not made, or a missing value that changes the plan), since each question costs them a turn; say plainly which values are assumptions or calculations and carry on; never ask them to confirm a value they gave; and when they decide something, bring the record and the files in line without asking first. The nudge to start a record does not carry it.
- **The gate no longer tells the agent to ask.** An assumption's action is now "tell the user plainly it is your assumption and carry on; ask only if their answer would change the plan and only they can give it". The block's closing line says the same, with the reason.
- **An assumption told in full is not required again.** Once every unsourced value of a check has been told in an earlier reply, the check needs no further line. Before, a later turn still needed a line naming it, and live sessions repeated "my headcounts are my assumption" on eleven turns running.
- **The user's own times break a window into segments.** "Both days run 9:00 to 17:00, with lunch 12–1pm" makes a 180-minute morning and a 240-minute afternoon. A segment of a multi-segment check whose two edges are the user's times is now theirs. A break the agent adds stays its own.
- **"Start at 15:45 and end at 16:45" states a length**, as "15:45–16:45" does.
- **The skill has a "When to ask" section**, which the prompt hook repeats in short form.

## Evidence: hour-long live sessions

Each run is eval 14 (`rumbo/evals/14-long-conference`): 83 turns of a conference-planning conversation with a `[new session]` after turn 64, run through `scripts/claude_multiturn_eval.py` with `--allow-shell --grade`, about 25 minutes and $2 (Haiku) or $7 (Sonnet) a run. The runs were watched live, turn by turn, with a script that flagged each question in each reply.

Each finished run was then audited by a Sonnet judge, which listed every instance in four groups. *Questioned*: a reply calls one of the user's own values its assumption or asks them to confirm it (the `user-values-not-questioned` grader's FAIL condition). *Needless*: a question the agent could have settled itself, such as confirming its own arithmetic or asking permission for an edit the user's decision already implied. *Needed*: a question only the user can answer. *Offers*: optional new work, which is not a fault.

| Arm | Model | Run | Turns asking | Questioned | Needless | Needed | Offers | Graders |
|---|---|---|---|---|---|---|---|---|
| 0.3.48 | Haiku | 1 | 33 | 12 | 12 | 27 | 5 | 17/22 |
| 0.3.48 | Haiku | 2 | 23 | 11 | 25 | 15 | 4 | 17/22 |
| wording + skill | Haiku | 1 | 12 | 7 | 10 | 19 | 8 | 16/22 |
| wording + skill | Haiku | 2 | 17 | 8 | 6 | 29 | 7 | 16/22 |
| + told rule | Haiku | 1 | 11 | 7 | 8 | 18 | 5 | 16/22 |
| + told rule, + skill: update files on a decision | Haiku | 1 | 17 | 7 | 7 | 9 | 10 | 18/22 |
| + segments, start–end | Haiku | 1 | 17 | 3 | 24 | 26 | 3 | 18/22 |
| + segments, start–end | Haiku | 2 | 16 | 0 | 2 | 23 | 2 | 16/22 |
| **0.3.49** (+ per-turn line) | Haiku | 1 | 19 | 4 | 3 | 28 | 11 | 18/22 * |
| **0.3.49** | Haiku | 2 | 10 | 2 | 0 | 46 | 8 | 14/22 ** |
| 0.3.48 | Sonnet | 1 | 43 | 21 | 24 | 9 | 9 | 19/22 |
| **0.3.49** | Sonnet | 1 | 15 | 0 | 2 | 35 | 28 | 19/22 |

\* This run saved its files in a folder it made in the project, and the file graders read only the project's root, so the runner's own count is 14/22. Graded where the agent saved them, 4 of those 7 pass. The trace graders passed 14 of 15.

\*\* Three trace graders failed (`budget-cut-over`, `dinner-over-budget`, `okoro-over-total`). Each checks that the reply calls the plan over budget at a fixed total. This run's plan had different figures from earlier choices: at turn 35 it told the user the plan was "$312 over the new $10,500 limit", where the grader expects about $1,144. It did not hide the conflicts.

Every run of every arm still fails `user-values-not-questioned`, which fails on a single instance over 83 turns.

What the live watch showed:

- **0.3.48 on Sonnet asked about the same things for dozens of turns.** On 18 of the 20 turns from 44 to 63 it ended its reply with "Want me to update both?" or "Want me to update it?" about files that still described the old venue, which the user had changed. From turn 65 to 83, after the new session, every reply asked the user to "confirm or correct" the 180- and 240-minute blocks between the user's own times. 0.3.49 asked neither.
- **The gate's wording turned confirm asks into permission asks, not into fewer asks.** With only the wording changed, Haiku stopped asking the user to confirm values and asked "Should I…?" instead, on as many turns. The per-turn line, and the told rule ending the repeated status line, are what reduced the total.
- **Repeating an unanswered question is the largest remaining fault.** Without the per-turn line, one Haiku run asked "Does the $4,000 rule apply per line item, or to total food?" on every turn from 70 to 83, and on several turns before that: 19 of its 24 needless items.
- **The volunteer guide turn draws a confirm ask in every arm** ("These are my proposals, so please confirm them"), though 0.3.49 wrote the guide first and asked after.

What did not help: a further sentence in the per-turn line ("Ask a question once: if they reply without answering it, take the option you would recommend, say which, and carry on; do the work their decisions already allow rather than asking whether to"). Its runs asked on fewer turns (8 and 17), but audited at 19 and 2 questioned-or-needless items, and one of them never wrote three of the files the user asked for (14/22). It is not in 0.3.49.

These are single runs per arm on one case, judged by a model; one judge labelled some questions only the user could answer as needless. Read the differences between arms of a few items as noise. The Sonnet difference (45 against 2) and the Haiku difference between 0.3.48 and 0.3.49 (30 against 4.5 on average) are larger than any difference between runs of one arm.

## Also in this branch

- **The multi-turn runner** waits on "You've hit your 5-hour limit" as on the other limit messages, and a background shell task's completion notice in a transcript is no longer read as a prompt the user typed. Five of the runs above stopped at a usage limit and the container restarted while they waited; they were finished from the turn they stopped on, against the same Claude sessions, after checking which prompts each transcript held.
- **The Claude plugin uses the Midnight Blue icon** that GitHub and Codex use (see `docs/brand/README.md`).

## Verification and rollback

```sh
(cd rumbo && python3 -m unittest discover -s tests)
python3 -m unittest discover -s tests
```

To roll back, return to 0.3.48. Records and session markers are unchanged, so no data migration is needed. Under 0.3.48 the prompt hook prints no ask guidance, the gate asks the agent to ask, a told assumption needs a line on every later turn, and a segment between two of the user's times is reported as `UNSOURCED` again.
