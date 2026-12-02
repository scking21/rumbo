# Scope of a recurring date change

An edit to one occurrence can change the following due date by weeks if the reader accidentally restarts the cycle. The published frequency lane includes a fortnightly move from February 15 to February 20. “For that occurrence only” leaves February 29 due. “Restart the cycle there” makes March 5 due.

The standalone Python module exposes `predict(case)` for the repair, `baseline(case)` for the published scoped reader it replaces, and `legacy_baseline(case)` for the published flat reader. Each accepts the public request, inclusive date window and typed history. Callers receive the same ordered date-list or clarification object as the published lane. The calendar parser and both comparators are copied from the published lane 06 experiment, whose source SHA-256 is `4bcb7bb6caac3356806c8184ecabe93b58b48a18e1513e96f0cd37fb666d8f6a`.

The repair recognizes an explicitly scoped exception or an instruction to retain the original schedule, then recovers the ordinary due dates and applies the named substitution. It verifies the source occurrence even when it falls outside the requested window. Skip, cutoff and final count still constrain the returned dates. When the destination collides with another due date the list contains that date once. A missing source occurrence or recognized contradictory instruction returns clarification.

The experiment assumes one schedule, one named move and ISO civil dates. Recognition uses a finite English phrase grammar. An unqualified move retains the published scoped reader's restart behavior. Explicit reset controls likewise use the published grammar. The old grammar still cannot enumerate ranked working days.

## Development checks before independent validation

| Public development input | Flat reader | Published scoped reader | Repair |
| --- | ---: | ---: | ---: |
| 14 published hand cases | 9 | 12 | 13 |
| 1,400 published smoke seeds, 0–1399 | 988 | 1,313 | 1,313 |

Both frozen comparators reproduced the original outputs on all 1,414 inputs. The additional public quality-review counterfactual for seed 6 yields April 12 as the date after the March 29 move to April 1. The published scoped reader returns April 15. These checks use already published evidence and cannot estimate fresh transfer.

Run `python -B -m unittest -v test_dev` from this directory for eight development checks covering the public pair, scoped history, window boundaries, a collision, count and skip composition, cutoff, missing evidence, conflicting instructions and an unqualified move. The model and tests use only the Python standard library.
