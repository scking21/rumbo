# Packing the evidence for a dispatch handoff

The lane 11 research agent authored this deterministic experiment. A sender asks for a signed publication to be delivered according to its order. The receiving operator needs the exact recipient, encoding and handling instruction, plus a complete chain from the requested order to the dispatch. The selection policy can read the full index. The operator sees the order identifier and the selected source fragments only. A fragment costs its original character count plus one terminating newline. The budget covers the handoff, and every transmitted fragment must be complete.

The greedy comparator packs the exact order first and then ranks available records by request-word overlap per character. It boosts records referenced from the selected chain and dispatches containing actionable fields. A newly selected prerequisite can connect a previously packed fragment. The candidate follows references using Dijkstra's algorithm with the serialized fragment lengths as positive costs. It prunes paths beyond budget and reconstructs the cheapest complete chain. Both policies run the same downstream operator. Parsing takes linear time in source characters. After parsing, the candidate visits reachable references with a priority queue. The greedy comparator can rescore the entire source list once per selected record.

## Data and scoring

Each generated order has one to five alternative documented routes. A complete route uses two to four fragments including the order and final dispatch. Seeds vary route depth, missing links, publication, destination, encoding, handling, distractor content, source verbosity, wording, order and slack. Some unrelated orders with similar identifiers even carry identical dispatch instructions. The wide-index family increases branching and alternates complete and incomplete routes. The one-character-short family sets the budget immediately below the known cheapest complete route. The roomy family permits the whole index.

The generator computes the answer from its intended dispatch and the lengths of the complete routes it constructed. It gives the policies only the public order, request, sources and budget. On feasible cases, exact credit requires the three correct dispatch fields and confirmed support. The shared operator establishes support by traversing the actual selected text from the specified order. On infeasible cases, requesting extra space is correct. An unsupported guess gets no dispatch credit. Different sufficient chains can justify the same outcome.

## Development checks

Run `python -B evaluate.py` in this directory. Five manually constructed cases cover an exact boundary, one character less, a cyclic dead branch, non-ASCII text, a shared suffix and a budget smaller than the root. Exhaustive search over all subsets of each hand case confirms its manually identified minimum cost. A neighboring order carrying identical dispatch fields grants no authority for the requested one.

On seeds 0 through 2,047, all 2,048 public inputs were distinct. The baseline matched 1,439 outcomes and the candidate matched 2,048. Both correctly deferred on all 343 impossible budgets. Of 1,705 feasible actions, the baseline supported 1,096 and the candidate supported 1,705. In 31 of the 609 missed feasible cases, a dispatch in the baseline packet matched all three expected fields, illustrating the difference between recovering values and proving which order authorized them.

| Family | Baseline exact | Candidate exact | Cases |
| --- | ---: | ---: | ---: |
| Single route | 373 | 373 | 373 |
| Competing routes | 196 | 339 | 339 |
| Missing reference | 131 | 331 | 331 |
| One character short | 343 | 343 | 343 |
| Roomy | 356 | 356 | 356 |
| Wide index | 40 | 306 | 306 |

Packets averaged 197.7 characters for the baseline and 164.7 for the candidate, counting empty packets on infeasible cases. With the same pre-generated cases, four alternating passes measured median per-policy CPU time of 51.4 and 14.8 microseconds per case, respectively. Timing includes parsing, selection and the receiving operator. It excludes generation and scoring. These local Python measurements depend on implementation and host.

## Scope

Each alternative is individually sufficient, positive-cost fragments have unique IDs, and all complete routes for an order authorize the same dispatch. Those assumptions make the cheapest proof a shortest-path problem and explain the candidate's perfect score here. The model does not cover evidence that must combine several branches, conflicting dispatches, cryptographic authenticity, evolving source versions, or interpreting references in free text. Character budgets also differ from tokenizer budgets. The 2,048 development cases share the generator used in the campaign. The hand cases test graph and serialization behavior but do not establish performance on natural user handoffs.
