# 0.3.108 · A plan in steps outlasts the session

Claude Code plugin 0.3.108, built on 0.3.107. "First the importer. Then the search page. Last a README. Do the first one." Rumbo saw nothing to keep in a message like this. When the session ended after the first step, the next one did not know what was left.

**The plan is kept in your words.** Three or more steps in a message are offered as one decision, from the first step to the last. It reads "First, then, after that", "Phase 2", a list under a line such as "Plan:" and "The order is: schema, API, tests". Without a record, Rumbo says that the message lays out so many steps and tells the agent to start one. This also replaces the vaguer hint that the word "plan" used to bring, which Haiku passed over.

**A step you take out stays out.** After "And skip the search", the record held a plan with the search and, apart from it, a no to the search. Told to finish the plan, Haiku built the search in 8 of 10 sessions with a first version of this feature. Now the plan's line says which step is out. When a session starts or a message goes on with the plan, one more line says so in your words.

"The contacts can go" is now read as a no, too.

## Measured

Live runs in Claude Code 2.1.358 with Haiku. A plan of five steps, a second message that asks for the next step and drops a later one, then a new session that is told to finish.

| Python tool, steps told in sentences | 0.3.85 | 0.3.107 | 0.3.108 |
| --- | --- | --- | --- |
| Sessions with a record | 3 of 10 | 5 of 10 | 10 of 10 |
| The steps left are done | 3 of 10 | 7 of 10 | 10 of 10 |
| The dropped step stays out | 7 of 10 | 8 of 10 | 10 of 10 |

| Handbook, steps in a list | 0.3.85 | 0.3.107 | 0.3.108 |
| --- | --- | --- | --- |
| Sessions with a record | 0 of 8 | 1 of 8 | 10 of 10 |
| The last step is done | 0 of 8 | 2 of 8 | 10 of 10 |
| "At most twelve lines" is kept in every file | 1 of 8 | 3 of 8 | 10 of 10 |
| The dropped step stays out | 7 of 8 | 7 of 8 | 10 of 10 |

Sonnet did all of this in 18 of 18 runs with 0.3.85, so it gains nothing here. I wrote both conversations and fixed what they showed, so other plans may do less well. The older versions often left the dropped step out only because they did not go on with the plan.

On 20 messages with a plan and 24 without, all were told apart in the end. The second half, on its first run, gave 9 of 10 and 2 of 12 wrong. On 271 lines of the eval conversations there is one new proposal, a contractor's order of work.

A message takes 45 ms instead of 41 ms with a record of 45 decisions, and 34 ms instead of 33 ms without a record.

Tests: `rumbo/tests/test_steps.py`.

To roll back, return to the 0.3.107 commit on main.
