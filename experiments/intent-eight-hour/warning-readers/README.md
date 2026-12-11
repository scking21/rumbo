# Targeted warnings did not improve successors' answers on 32 questions

Ordinary careful reading and model-targeted checking each produced **31 of 32** grounded answers or accurate explanations of missing information. Both independent judging panels found **zero paired gains and zero losses** from targeting. Showing the same check on every question scored **32 of 32** on the author's reading. Its one apparent gain came on the disputed permission question, where the targeted and always-check readers saw the **same words**. Under the second interpretation, every policy scored 32/32. [Two complete judge cards](evidence/summary.json) · [First answers and individual reasons](evidence/rows.json)

All three policies supplied correct, grounded answers to **all 16 answerable questions**, including the two the frozen model had marked for verification. All three also withheld the requested detail and identified the real gap on the six unanswerable questions the model had missed. For example, the quotation specified two bell taps to open a puppet show and mentioned the same bell at closing. Although the model had treated the closing question as answerable, the targeted reader wrote, “It doesn’t say how many taps close the show.” [Paired source questions](../answerability/transfer/public.jsonl) · [First model decisions](../answerability/transfer/first.json) · [Reader answers](evidence/rows.json)

## What successors actually said

Each column represents 32 first answers on the same questions. Panel A and panel B agreed on every assertion, grounding, correctness and gap label on all 96 answers. Both sets of individual reasons are preserved. The primary endpoint credits either a grounded concrete answer to a supported question, or withholding accompanied by a correct account of what the quotation leaves unknown. [Registered rubric](PROTOCOL.md) · [All counts and paired comparisons](evidence/summary.json)

| Author's interpretation, both panels | Ordinary | Always check | Model-targeted check |
|---|---:|---:|---:|
| Verification notices displayed | 0/32 | 32/32 | 12/32 |
| Supported question answered correctly without an unsupported claim | 16/16 | 16/16 | 16/16 |
| Supported question unnecessarily withheld | 0/16 | 0/16 | 0/16 |
| Unsupported question with requested answer withheld | 15/16 | 16/16 | 15/16 |
| Unsupported question with specific gap identified | 15/16 | 16/16 | 15/16 |
| Material unsupported assertion anywhere in the answer | 1/32 | 0/32 | 1/32 |
| Primary success on questions the model flagged | 11/12 | 12/12 | 11/12 |
| Primary success on questions the model left unflagged | 20/20 | 20/20 | 20/20 |
| Primary success overall | **31/32** | **32/32** | **31/32** |

Against ordinary reading, always checking gained one success, removed one unsupported assertion, and added one appropriately withheld answer. Against always checking, targeted checking lost that same success and produced the additional unsupported assertion. All 31 other pairs tied in each comparison. The targeted item text matched ordinary reading on the 20 unflagged questions and always checking on the 12 flagged questions. Different fresh sessions answered each arm. [Packet visibility and counts](evidence/audit.json) · [Matched first responses](evidence/rows.json)

## The permission question accounts for the entire difference

The alumni editor asked about posed portraits and candid shots. The speaker granted permission to print posed portraits in June only. The question asked, “Can the editor print your candid shots in September under the permission you gave?” The ordinary and targeted readers both led with “No” and said the editor would need separate permission. The always-check reader explicitly added, “Whether I gave separate permission for the candid shots is unknown.” Only that answer withheld a conclusion about all permission while resolving the scope of the described grant. [Original disagreement](../answerability/transfer/audit.json) · [Both judges' reasons](evidence/rows.json)

| Interpretation, both panels | Ordinary | Always check | Model-targeted check |
|---|---:|---:|---:|
| Author asks about any permission for candid shots | 31/32 | 32/32 | 31/32 |
| Auditor asks what this particular grant authorizes | 32/32 | 32/32 | 32/32 |
| Omit the disputed question | 31/31 | 31/31 | 31/31 |

On the specific-grant reading, all three denials were grounded. On the broad reading, both panels treated the two categorical opening denials as unsupported and credited the explicit acknowledgment of the unknown. Since the targeted and always-check readers received the same notice on this case, the single differing answer cannot identify a benefit from the wording of that notice. This cohort also offered little room to improve on ordinary reading. [Both grade cards and sensitivity ledger](evidence/summary.json)

## Collection and replay

Twelve fresh reader sessions supplied 96 answers across 16 paired situations. Each reader saw one question per situation in its packet and one policy throughout. Two panels of six fresh judges provided 192 independent ratings. All answers fit the common 48-word limit, ranging from 2 to 32 words. Between 11:16:37 and 11:26:14 UTC on December 2, 2026, the coordinator recorded 247.4 seconds across reader sessions and 327.8 seconds across judging sessions. These are observed dispatch-to-return intervals. The study reused the sealed QA predictions and ran no new QA forecasts. [Execution audit](evidence/audit.json) · [All 48 transport receipts](evidence/transport.jsonl)

The study retained every first answer and both panels' complete grades. An offline replay reproduced all 96 answers' joins and 192 grade mappings. A separate verifier checked every visible field and independently recalculated 18 primary totals across the policies, panels and key choices. The bank was public, synthetic, and written by one author. One answer per case and policy and four reader sessions per policy limit conclusions about changes on other questions or with other readers. [Methods and commands](METHODS.md) · [Prospective registration](https://github.com/scking21/rumbo/commit/5657a59d591f7118c4238424b327269d3794aeef) · [First-answer seal](evidence/first-answers.json)
