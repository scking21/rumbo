# Evidence from independent model sessions

The groups below saved their first responses before the operator scored them. Each reader had its own context. The 20 long-running benchmark workers are separate Python processes that execute the frozen policies. Their timestamps and process CPU time measure the experiment run. The reader assignments measure model decisions on specific packets.

| Study | Reader assignments | What the responses show | Inspect the original work |
| --- | ---: | --- | --- |
| Ranking and recurrence | 4 readers, 46 cases | Exact on 22/22 ranking requests and 24/24 recurrence requests | [Packets](../transfer/native-followup/packets/) · [First returns](../transfer/native-followup/returns/) |
| Multilingual intent | 6 readers, 72 localized requests from 24 source IDs | 23/24 official labels in each language. All readers missed the same time-zone conversion. | [Packets](../transfer/multilingual/packets/) · [First returns](../transfer/multilingual/returns/) |
| Ordinary and fielded handoffs | 4 writers, 2 successors, 24 handoffs | Both formats recovered all 36 downstream answers under a 45-word limit | [Writer and successor returns](../transfer/summary-preservation/runs/) · [Paired ledger](../transfer/summary-preservation/results/ledger.json) |
| Short and long handoffs | 2 writers, 2 successors, plus independent review | The successors recovered 30/32 answers with 35 words and 32/32 with 85 words | [Original work](../transfer/summary-capacity/raw/) · [Per-question scores](../transfer/summary-capacity/results/items.csv) |
| Exact-item lookup cue | 6 readers, 24 assignments | Both arms made eighteen lookups, solved all twelve target choices and completed all twelve independent postings | [Actual desk operations](../transfer/handoff-lookup/evidence/events.jsonl) · [Reader assignments](../transfer/handoff-lookup/evidence/dispatch.jsonl) |
| Placement of a source quotation | 8 readers per cohort, 96 assignments in total | On the unmodified records the two views were identical. Under added crowding the alternative preserved two more independent tasks on Claude. | [Primary first submissions](../transfer/quote-placement/evidence/returns.jsonl) · [Stress-cohort submissions](../transfer/quote-placement/stress/evidence/returns.jsonl) |
| Marked visual reference on the separate transfer branch | 6 readers, 36 assignments | The image and spatial-text conditions each recovered 8/8 unique targets. List-only readers asked for clarification on all 8 corresponding trials. | [First returns and paired scores](https://github.com/scking21/rumbo/tree/b1fcf69f2b714f675f64b77e159262424b96cdcb/experiments/intent-transfer/replications/visual/run) |

These counts identify reader roles within each study. Additional agents designed interventions, independently wrote and checked reference answers, and audited the evidence. No elapsed inference-hours or account usage percentage is inferred from the assignment counts.
