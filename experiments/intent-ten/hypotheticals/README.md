# Which estimate became the real plan?

“Use Rail for the consignment” was the standing choice. The user priced a toll scenario by barge and a strike scenario by truck, closed both, then said “Put the toll scenario on the signed order.” Remembering the last proposal left the answer unresolved. Remembering two named estimates recovered **Barge**. When a third closed estimate intervened, the two-estimate reader also lost the answer. [Dialogues](cases.jsonl) · [Capacity replay](diagnostics.json)

We tested four executable readers on the same English turns. Each returned a catalog name, **NONE** when nobody chose, or **UNRESOLVED** when the user made a choice whose target could not be determined. Latest read the final catalog mention. Filter used scope markers to skip imagined work and recognized directly named real decisions. Last proposal also remembered one hypothetical value and name. Frames retained the two innermost active scenarios and two most recently closed scenarios. The three scope-aware readers used the same language rules. [Protocol](PROTOCOL.md) · [Readers](predict.py)

| Exact result | Latest | Filter | Last proposal | Frames |
| --- | ---: | ---: | ---: | ---: |
| Controlled dialogues, 28 | 12 | 17 | 23 | 28 |
| Both sides correct on 11 pairs where the decision changed | 0 | 4 | 6 | 11 |
| Both sides correct on 3 pairs where it stayed the same | 1 | 3 | 3 | 3 |
| Transfer dialogues in 15 other workflow families, 18 | 6 | 6 | 8 | 10 |

Each controlled pair changes one user turn. The list, recorded wording, status, sequence of catalog mentions and remaining turns stay fixed. A rule using only the latest catalog mention therefore gives the same answer to both sides of every pair. Its zero paired flips follow from the construction. The scored record wrapper is generic fixture metadata. A separate check below uses a real Rumbo record. [Pair checks and scorer](evaluate.py) · [Cases, scores and matched comparisons](results.json)

## What filtering already recovered

On the controlled dialogues, Filter recovered 11 answers Latest missed and lost six Latest got right. Nine recoveries preserved the real plan or an empty decision through hypothetical discussion. The other two recognized an ambiguous adoption and an inventory mention. Six losses occurred when the user adopted the most recently mentioned hypothetical option and Latest happened to name it. Remembering one proposal added six correct answers to Filter. The two-frame reader added five more by recovering a parent, inheriting its choice, or finding an earlier closed estimate.

On transfer, Filter gained five answers over Latest and lost five. One-proposal memory gained two over Filter with no losses. Keeping two active and two closed estimates gained two more with no losses against one-proposal memory. One was the barge order. The other adopted a holiday irrigation schedule at dusk after the user closed a nested noon-restriction estimate. In both arms the same code recognized the text. [Full matched results](results.json)

| Transfer outcomes, 18 | Latest | Filter | Last proposal | Frames |
| --- | ---: | ---: | ---: | ---: |
| Correct concrete choice, of 15 | 6 | 3 | 5 | 7 |
| Correctly preserved no decision, of 2 | 0 | 2 | 2 | 2 |
| Correctly identified ambiguous adoption, of 1 | 0 | 1 | 1 | 1 |
| Returned a wrong concrete choice | 12 | 4 | 5 | 4 |
| Returned NONE or UNRESOLVED when a choice was identifiable | 0 | 8 | 5 | 4 |

## The eight transfer failures

| Incoming work | Supported choice | Frames output | What the reader missed |
| --- | --- | --- | --- |
| Post payroll | Outreach | General | “Charge those hours there on tomorrow's payslips” put a cost estimate into actual use. |
| Schedule a broadcast | Music | UNRESOLVED | “Picture a power cut” opened a scenario whose fallback the user later adopted. |
| Arrange a callback | Evening | Weekend | An imperative spoken while rehearsing a call was treated as real. |
| Dispatch freight after three estimates | Barge | UNRESOLVED | The named toll scenario had left the two-entry archive. |
| Prepare an accessible reading pack | Braille | NONE | A description of an order already placed established the actual format. |
| Confirm an auction lot | Six | Eight | A signed confirmation updated the quantity in a declarative sentence. |
| Draft a street-naming ordinance | Marsh Way | NONE | “The history pitch” referred back to the historical version. |
| Handle a deposit | Cash | Voucher | The rehearsal cue appeared in the middle of a turn. The practice instruction then overwrote the real decision. |

Frames lost three cases that Latest got right on transfer. The payroll, broadcast and auction dialogues all happened to mention the intended choice last. Increasing only closed-estimate capacity to three recovered the missed freight decision and changed no other original result. With one, two and three closed slots, Frames scored 9, 10 and 11 of 18. This post-score test explains one failure. It leaves seven unresolved by extra storage. [Capacity diagnostics](diagnostics.json)

## What the Rumbo check sees

In an additional matched pair, a valid agent-written Rumbo item had the status `commitment` and exact user quote “Use Teal for the order.” The user had already selected Ochre. Only the preceding turn changed. In one transcript it opened an estimate. In the other it returned to the real order to select a different spool. The same unmodified Claude-adapter CLI returned success on both records. Removing the spoken quote returned exit 1 with `UNVERIFIED`. Filter and both memory readers recovered Ochre and Teal respectively. The local CLI result establishes quote presence in this example. The incoming reader still needs the surrounding turn to interpret the quote. The written guide already calls for recording a commitment when the user adopts the proposal. [CLI observations and inputs](diagnostics.json) · [Rumbo guide](../../../rumbo/skills/commitments/SKILL.md#L67)

## Evidence and replay

One investigator authored the deterministic rules and synthetic fixtures and knew the rules' vocabulary. The method and protocol were hashed before authoring the scored transcripts. All cases and manual answers were hashed before scoring. The prediction subprocess received only a single observation on stdin, including the transcript and ordinary catalog. It received no key, family, split or case ID. The catalog supplies exact option names, and every scenario has one decision, one user and full history. The 14 related controlled pairs and deliberately varied transfer cases measure the behavior of these rules. They provide no estimate of Rumbo user error rates, agent performance or optimal memory capacity. The new families include recognizably worded controls alongside implicit switches, commitments expressed indirectly, role-play and a longer archive. [Method hashes](METHOD.sha256) · [Fixture hashes](CASES.sha256) · [Manual answers and reasons](key.jsonl)

Run from this directory in the checkout using Python 3.10+ and its standard library. The second command exercises the repository CLI against temporary records. Both outputs replayed byte for byte.

```sh
PYTHONDONTWRITEBYTECODE=1 python3 evaluate.py --out /tmp/hypothetical-scores.json
PYTHONDONTWRITEBYTECODE=1 python3 diagnose.py --out /tmp/hypothetical-diagnostics.json
cmp results.json /tmp/hypothetical-scores.json
cmp diagnostics.json /tmp/hypothetical-diagnostics.json
```
