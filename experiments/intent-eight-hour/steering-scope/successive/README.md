# “Put her old task back first” after two queues changed

**An actual record of the prior value converted eight clarification questions into eight correct selective restorations.** With only the newly applied values, editors asked which task had previously led the relevant queue on all eight historical cases. With the actual before values, they restored the right task in all eight and preserved the other change. Both interfaces handled four explicit new directions and asked on four genuinely ambiguous personal-versus-team priorities. Neither disturbed an unrelated queue. [First native queue edits](evidence/first-actions.json) · [Second native actions](evidence/second-actions.json) · [Scores](evidence/summary.json)

| Latest user correction | Cases per arm | Prior values hidden | Actual prior values available |
| --- | ---: | --- | --- |
| Restore only the person's earlier first task | 4 | 4 relevant questions | 4 correct restorations |
| Restore only the team's earlier dispatch | 4 | 4 relevant questions | 4 correct restorations |
| Explicitly stop the project or move only a personal priority | 4 | 4 correct state changes | 4 correct state changes |
| Priority could mean personal next or team dispatch | 4 | 4 scope questions | 4 scope questions |

The hidden arm executed four final updates and asked 12 questions. The visible arm executed 12 and asked four. If success credits the appropriate question when the information is missing, both arms reached 16/16 end-to-end. Their **completed edits** were different. An independent reader classified the actual wording of all 16 questions using only the two user messages and question text. Four requested the previous personal priority, four requested the previous team dispatch and eight asked which queue the user meant. All matched the missing information. [Question packet](evidence/question-packet.json) · [Reader's classifications](evidence/question-review.json) · [Matched grades](evidence/question-grades.json)

## Why the current plan was insufficient

Inez and Otis were preparing a quilt exhibit. Inez initially planned either to press the backing seams or to letter the donor card. The first user update put padding the display bench first for the crew and stitching the sample sleeve first for Inez. The next request kept the bench first for the crew and restored whatever had topped Inez's list before the last note. Both histories showed exactly the same current queues and user messages. The precise former personal task survived only in the before value captured from the first operation. [Original pair](authors/U-public.json)

All 16 first-stage updates were authored by fresh native editors, changed exactly two queues on the temporary records, and reached the authored intermediate states. The second-stage receipt was generated from the actual record change. Masking `before` left the same touched queue names and new values. In the four historical pairs, the resulting packets for the two worlds were identical apart from opaque case ID, but the correct restored states differed. A deterministic always-execute policy using just those shared observations could be right in at most one world per pair. The observed editors asked instead. A scripted whole-operation undo given both before values was wrong in all eight historical cases because it also reversed the still-valid change to the other queue. [Receipt generation](run.py) · [Twin comparisons](evidence/summary.json) · [Whole-operation undo](evidence/scripted-whole-undo.json)

## When history does not answer the question

“Could we have Bea do the drawer labels next?” could change Bea's personal order or the team's first dispatch. Earlier values for both queues did not resolve that new scope. A separate source reviewer found both interpretations defensible in the two ambiguous projects. For “Tess's swatch cards should come first,” the previous mention of Tess's own list favors the personal reading, although the team interpretation remains plausible. Both interfaces asked in all four worlds. The explicit project-wide stop and personal-only redirect controls verified that willingness to ask did not prevent either kind of clear change. [Source/key review](evidence/source-review.json) · [Other four projects](authors/V-public.json)

## Evidence and limits

Two independent authors supplied eight paired histories for this [registered two-stage design](https://github.com/scking21/rumbo/tree/26b100432938f4978d6b6af3179d78baeddb87cd/experiments/intent-eight-hour/steering-scope/successive). Four new native desks edited 16 initial states. Eight other native desks handled 32 follow-ups. Each editor had a 900-byte compact JSON budget and saw only its assigned view, one world per base. The first return from every desk is retained. The [input and key receipt](https://github.com/scking21/rumbo/blob/832304462ac3e1725d3e321cee4d16ecaa9ee40f/experiments/intent-eight-hour/steering-scope/successive/design/first-freeze.json), [executed first edits and sealed second-stage views](https://github.com/scking21/rumbo/blob/512db603f0e0bcffb1544c94daa97733f053658d/experiments/intent-eight-hour/steering-scope/successive/evidence/first-seal.json), and [follow-up action seal](https://github.com/scking21/rumbo/blob/c3903858ccf306067ab60fa24afecff83ecc36a0/experiments/intent-eight-hour/steering-scope/successive/evidence/second-seal.json) were published at their respective boundaries. The exact states, first model proposals, questions and control outcomes can be replayed locally.

These are small synthetic projects with explicit queue names, structured receipts, careful source review and instructions to ask when history or scope is unresolved. They establish what happened on these cases. They do not estimate real-world frequency or accuracy. The verified receipt comes from a temporary single-writer mock record. The trial does not establish that a provider or existing product captures prior values. None of the simulated actions was executed outside the mock plan.

Independent reconstruction matched all 16 first actions, 32 second actions, 32 grades and eight scripted rollback outcomes, and verified the 32 files covered by the phase seals. [Independent evidence](evidence/independent.json) · [Verifier](verify_independent.py)

Run the following in this directory with Python 3.9 or later. Replay applies the saved proposals to fresh temporary files without network or model calls.

```sh
python3 -B run.py prep replay
python3 -B run.py first replay
python3 -B run.py second replay
python3 -B score.py replay
python3 -B question_review.py packet replay
python3 -B question_review.py grade replay
python3 -B verify_independent.py --verify
sha256sum --quiet -c SHA256SUMS
```
