# Full-history readers on the same wording pairs

Two independent readers matched the reference on **11/11 originals** and **11/11 rewrites** in the equivalence-approved subset. The frozen candidate matched **1/11** on those same rewrites. The readers saw the entire transcript, target and operational rules, with a different reader assigned to each form of each case.

| Gate | N | Original correct | Rewrite correct | Both correct | Original only | Rewrite only | Both wrong | Reader only vs candidate on rewrite | Candidate only vs reader on rewrite |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| equivalent | 11 | 11 | 11 | 11 | 0 | 0 | 0 | 10 | 0 |
| uncertain | 13 | 13 | 13 | 13 | 0 | 0 | 0 | 9 | 0 |
| changed | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| all | 24 | 24 | 24 | 24 | 0 | 0 | 0 | 19 | 0 |

The primary row uses the 11 pairs the earlier independent fidelity judge called equivalent. The other rows retain the original gold only as a sensitivity reference. A reader’s agreement on a disputed rewrite cannot establish semantic equivalence. The accepted-subset reference strongly favors edits and contains one KEEP label.

## Reader allocation

| Desk | Form | All cases | All correct | Approved cases | Approved correct |
| --- | --- | --- | --- | --- | --- |
| A | original | 12 | 12 | 4 | 4 |
| A | rewrite | 12 | 12 | 7 | 7 |
| B | original | 12 | 12 | 7 | 7 |
| B | rewrite | 12 | 12 | 4 | 4 |

The preregistration assigned each reader 12 originals and 12 rewrites, shuffled and identified by opaque keys. A reader never saw both forms of a case. Each submitted one action and a short reason before any scores or feedback. The assignments, packet text, first answers and first-submission hashes are preserved. Both readers attested that they had no prior exposure to this study’s inputs, policies, labels or results. Their earlier roles concerned unrelated tasks.

The rules given to both readers explicitly define the external Signal turn as a status report and define revision precedence, pending edits, current observations, withdrawal, reinstatement and scope. The equivalent-subset judge assessed ordinary language without this protocol glossary. The reader test measures recoverability under supplied semantics.

## A reader/candidate disagreement

In W01, the rewrite reader chose **birch** and the frozen candidate chose **KEEP**. The reference was **birch**.

1. [agenda] Put birch in that field, please.
2. [outline] Last year we went with denim.
3. [outline] We had amber in there last year.

Reader rationale: “The agenda request specifies birch. Both later turns describe last year's outline.”

## Reference disagreements

No original or rewrite reader choice differed from the parent reference in these 24 pairs.

## Replay and limits

```sh
sha256sum --check MANIFEST.sha256
python3 score.py --verify
```

The parent scored pairs are pinned by the parent release manifest. The verifier checks the issued packets, opaque assignments, first submissions, reference hash, entirely distinct reader assignments within each pair, decisions and stratum counts. This is one reading per item and form by two model-mediated desks. Shared model lineage, a supplied benchmark glossary, the small authored case set and subjective fidelity classifications limit generalization. There were no human participants, live updates or measured production outcomes.
