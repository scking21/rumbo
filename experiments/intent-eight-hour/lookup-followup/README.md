# How much did opening the first lookup pointer recover?

With a 200-character first lookup, the shipped CLI displayed zero whole target quotations across 48 questions. Opening the first pointer recovered **44/48**. It cost 48 additional item reads, four of which returned a distractor. Asking for 400 characters in a single call already recovered **44/48**. An 800-character first call recovered **45/48**. The result describes transport of the intended item on selected crowded records. A returned quote can still concern a different decision. [Registered comparison](PROTOCOL.md) · [Outcome counts and invocation timing](evidence/summary.json)

| Strategy | Complete quotes | Additional calls | Mean emitted characters per case |
|---|---:|---:|---:|
| Start at 200 and open the first result if it is a pointer | 44/48 | 48 | 443.2 |
| Start at 400 and apply the same rule | 44/48 | 0 | 267.7 |
| Request 800 in one call | 45/48 | 0 | 366.5 |

Both constrained strategies recovered the same 44 target quotations as the single larger call on those cases. The larger call recovered one additional target. Three cases failed all three strategies. No combined transfer exceeded 800 characters. On this layout selection there was no skipped target pointer hiding below the first result. A separate full-grid run measures the frequency of displayed pointers under a broader set of placements.

The experiment made **192 real calls** to the shipped CLI. For each question the two 800-character comparisons share the same actual response. The 48 questions were drawn from an already examined cohort. Each received one deterministic arrangement of synthetic neighbors. The findings describe retrieval in this sample. They do not establish a best budget for real projects or whether a successor drew a supported conclusion. [First outputs and timings](evidence/returns.jsonl) · [Crowding and budget study](../budget-pressure/README.md)

Run the following from this directory to recompute the table and then invoke the pinned shipped CLI again. A checkout must contain the shipped revision named in the summary.

```sh
python -B run.py verify --out evidence
python -B run.py replay --out evidence
```
