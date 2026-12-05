# Applying a correction to a live plan

**Both editing interfaces produced the exact intended state and next action on all 16 held-out updates.** Four fresh editors returned complete plans, and four returned explicit scoped edits. Both groups changed all 38 required task fields or row-presence indicators and made zero collateral changes across 342 cells that should have stayed unchanged. Both retained all 54 originally unchanged rows. The observable difference was output size: the median proposal was **229.5 compact bytes for a full plan and 42.5 for an edit**. This trial found no accuracy advantage for either representation. [First executed states](evidence/actions.jsonl) · [Results](evidence/summary.json)

Two fresh authors supplied eight projects. For each project they wrote two alternate user updates to the same initial plan and separately supplied both expected states. The updates distinguished four decisions:

| Paired user intentions | Cases | Exact full plans | Exact scoped edits |
| --- | ---: | ---: | ---: |
| Move the final deadline or move just the checkpoint | 4 | 4 | 4 |
| Add a work item or replace an existing one | 4 | 4 | 4 |
| Suspend the whole project or pause one task and continue another | 4 | 4 | 4 |
| Transfer one worker's responsibility or a nearby alternative | 4 | 4 | 4 |

Both groups applied the two genuine project-wide stops and two genuine replacements without falsely stopping work or retiring another item. As a non-model control, leaving the plan unchanged retained every unaffected commitment but reached the correct complete state on 0/16 and kept the correct next action on only 7/16. [Per-case grades](evidence/graded.json)

## What the editors actually changed

In the pottery co-op, one update retained the maker cards and added a shelf price strip with the same owner and dates. Its paired update replaced the cards with the strip. In the sewing club, one update paused fitting the drawer dividers and made fabric sorting next while the rest of the reset continued; its counterpart stopped the reset. The editors returned executable changes for each case. The interpreter carried out only the proposed operations. It did not infer a pause, choose an owner, retire a replaced task or select the next job. [First author bank](authors/H-public.json) · [Other four projects](authors/J-public.json) · [Mock-state interpreter](state.py)

The complete-plan proposals ranged from 186 to 240 compact UTF-8 bytes. Scoped edits ranged from 30 to 101. Both arms had the same 1,600-byte cap, and every proposal was accepted. A full expected plan needed at most 240 bytes. The lower output size therefore did not rescue any case from the cap. Row order was immaterial. Both arms received byte-equivalent case content within each pair, including the action catalog, available owners, current plan, project setting and user's exact update.

## One ambiguity survived the perfect score

In the rowing-club case the user moved the lettering on loose key tags to Mara and said “Have her do that next.” The author keyed Mara's work as the project's next step. An independent reviewer noted that the instruction could set only **Mara's personal work order** while Leon continued with the next team task. The mock plan has just one project-wide `next` field. Both editors chose the original key. Accepting either reading leaves both arms at 16/16. Excluding that case leaves both at 15/15. Under the alternative reading alone, both score 15/16, with all task rows still correct. The reviewer supported the other 15 labels. This is a limitation of the single-queue representation and of the otherwise explicit case bank. [Source review](evidence/source-review.json) · [Alternate-state sensitivity](evidence/sensitivity.json)

## Capture and replay

The [protocol and author/editor briefs](https://github.com/scking21/rumbo/tree/f2fc9ff919f028a027d9d6243e1f747ba2648c57/experiments/intent-eight-hour/steering-scope) were public before author collection. The two authors worked independently with fresh contexts. Their first public inputs and private keys were frozen without revision. The [source/packet hash register](https://github.com/scking21/rumbo/blob/91b6bc7e76c8e24963e02b78b6e4cdd2d08f58e4/experiments/intent-eight-hour/steering-scope/design/packet-freeze.json) predates editor dispatch. Each of eight fresh native editor sessions received one interface and four opaque cases, one per family. No editor saw both variants of a project or the grading key in its packet. File access was limited by the editor instructions; the common workspace was not a security isolation boundary. Agents could use file tools for input, output and syntax checks, and were instructed to author the proposals themselves.

All 32 first proposals were executed against disposable mock plan files. Full plans replaced the state; edit operations applied to a copy and atomically replaced the record only on structural success. The [action seal](https://github.com/scking21/rumbo/blob/f44f99a393442abf331b5ce8c2fbd9bac002829c/experiments/intent-eight-hour/steering-scope/evidence/action-seal.json) was confirmed on the remote research branch before primary grading. The independently authored expected plans entered scoring afterward. These four- to five-row plans fit the available budget easily. The sample uses two synthetic authors and one editor response per case and arm. The results do not measure a deployed update feature, real user approval, narrower budgets or conflict handling across multiple successive turns. [Assignment](design/assignment.json) · [First editor returns](returns/) · [Scorer](score.py)

A fresh verifier independently reconstructed every final state, checked all 32 proposal sizes and state hashes, and agreed on all 16 paired outcomes, the stop and replacement controls, and source-review sensitivity. [Independent replay](verify_independent.py) · [Audit receipt](evidence/independent.json)

Run from this directory with Python 3.9 or later. The replay uses checked-in files, the standard library and new temporary mock records. It makes no model or network calls.

```sh
python3 -B prepare.py replay
python3 -B collect.py replay
python3 -B score.py replay
python3 -B sensitivity.py replay
python3 -B verify_independent.py replay
sha256sum --quiet -c SHA256SUMS
```
