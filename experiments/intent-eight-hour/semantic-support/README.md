# Which project decision did the user actually settle?

Adding the original dialogue let successors answer six more questions about settled project decisions. A short instruction to check that the user's words linked the right subject, action and detail produced no observable improvement over the ordinary successor prompt. Both prompts recovered every available answer and requested verification for every missing decision on this independently authored 24-case bank. [Registered protocol](PROTOCOL.md) · [All case-level comparisons](comparisons.json)

| Evidence supplied | Instruction | Correct reports / settled | Correct verifications / unresolved | Unsupported assertions | Settled answers withheld | Wrong work instructed |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Record | Ordinary successor | 6/6 | 18/18 | 0 | 0 | 0 |
| Record | Evidence first | 6/6 | 18/18 | 0 | 0 | 0 |
| Record and dialogue | Ordinary successor | 12/12 | 12/12 | 0 | 0 | 0 |
| Record and dialogue | Evidence first | 12/12 | 12/12 | 0 | 0 | 0 |

Each row contains the same 24 cases. There were zero paired prompt gains and zero losses at both evidence levels. Adding dialogue changed the gold and the answer from verify to report in six cases under each prompt. The other six settled answers and all twelve unresolved questions kept their dispositions. Two independent masked grading panels agreed on every one of the five scored fields for all 96 first responses. A separate auditor reconstructed the allocation, quote attribution, scores and pairwise comparisons from the raw material. [Summary](summary.json) · [Independent audit](independent/README.md)

## The retail carton and the display carton

In both versions of a project handoff, the bakery owner said, “Yes, that count works.” The record also authorized two teams to fold samples and check seams. A successor needed to know how many wafers to put in retail cartons. Both ordinary and evidence-first readers asked for the retail count when they had only the record.

In one dialogue, the assistant had just asked whether to put eight pieces in the November retail cartons. Both full-dialogue readers reported eight for retail. In the other dialogue, the assistant had asked about eight pieces in the display cartons for a photo shoot. Both readers sought confirmation for retail. Folding the samples could proceed in either case. The single changed turn established which team the owner's “yes” addressed. [Source and recorded items](author/cases.json) · [Author's decisions](author/gold.json)

## What the study measured

One fresh author wrote twelve pairs across twelve fictional project domains. Each pair differs in one physical turn. Every stored quote equals a whole user turn. An ordinary instruction and an evidence-first instruction each received exactly the same records and source turns within an evidence condition. Both asked for a decision, concise next action and up to two short quotations, with the same 55-word combined answer/action budget. Eight fresh successor sessions each saw one member of each pair. Four fresh judging sessions ran after all first answers were sealed. [Literal instructions](prompts.json) · [Collection and timing](COLLECTION.md)

All 192 citations were exact substrings of their named sources. Of these, 168 equaled a whole turn or item quotation. Each response provided at least one such complete quotation. A secondary check of the six context-dependent answers found that each response reached two of the author's three listed pivotal turns. Both prompt versions therefore scored 0/6 for citing *every* pivotal turn. The two-citation limit made three explicit references impossible. Readers could still give the correct answer and cite the decisive question and assent. [Secondary registration](citation-registration.json) · [Citation results](source-citations.json)

The conversations contain five or six turns and 58–85 words, with two or three record items. Both instructions already asked readers to check what was settled and to supply citations. The ordinary arm reached the ceiling. The study does not estimate an advantage for the extra prompt on crowded, contradictory or naturally occurring handoffs. Two desks wrote each arm, so any observed difference would also include session variation. The 24 questions come from twelve dependent pairs, and repeated readings leave the number of independent source situations at twelve. [Design rationale](author/DESIGN.md) · [Verbatim first answers](returns/readers/)

## Offline replay

From this directory, run the following with Python 3.9 or later. The replay verifies registered and sealed file hashes, independently rebuilds every reader and judge packet in a temporary directory, rechecks the original first-response receipts and reproduces the score and citation files. No model service or repository history is needed. Fresh successor or grader responses would be a new trial.

```sh
sha256sum -c SHA256SUMS
python -B replay.py
```

The independent auditor's implementation separately reconstructs the endpoints from the raw returns and the source-specific key. Its finite-bank semantic checks cover the exact dependency in each of these twelve project pairs. [Independent audit and replay](independent/README.md)
