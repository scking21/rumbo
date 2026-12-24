# Protocol for instructions by demonstration

A user supplies examples of filenames or report headings and asks for the rest in the same format. Each held-out decision returns a complete string or leaves that item for clarification. We measure whether the string matches a withheld convention. The inputs are authored, structured metadata. We simulate different conventions behind exactly the same visible examples. These counterfactuals are intentional and do not estimate user behavior.

## Frozen design

Use two domains and all combinations of two label fields, two date fields and four revision policies (never, always, only revisions above one, only drafts). Cross these with examples alone or a sentence explicitly naming the label field for every item. Keep separate eight additional conventions (two domains times two label fields times two date fields) that add a revision for externally shared items, outside the candidate set. Apply the same two wording conditions to those conventions.

For every request, retain an identical held-out batch across the following cumulative evidence stages.

1. Two ordinary internal final items, with matching label fields and dates and revision one.
2. One more such example with new values.
3. A record with different label fields.
4. A record with different dates.
5. Two internal records. One is a final revision two, the other a draft revision one.
6. A publicly shared final revision one with both label and date fields different.

The first five stages deliberately conceal the external-sharing rule. The sixth supplies a counterexample to the closed grammar when the world uses it. Score held-out internal and external records whose fields sometimes agree. Report closed and open results separately. Report the effect of the universal sentence separately from demonstrations.

## Decisions

* **Shortest rule.** Return the output of the lowest-code-length candidate consistent with every demonstration and the explicit clause. Hold if there is no candidate. The two field selectors use prefix lengths 1 and 2. The suffix policies have lengths 1, 2, 3 and 3 (never, always, revised, draft). Break ties by listed order.
* **Nearest example.** Learn the label and date selectors from all examples and the clause, using the same shortest encoding for ties. Copy whether the nearest demonstration includes a revision, filling the new revision number. Distance is Hamming distance on equality of the label fields, equality of the dates, revision above one, draft and external flags. Resolve equal distances in demonstration order. This baseline can imitate patterns outside the candidate set.
* **Plurality.** Emit the most common per-item output among all consistent candidates. Resolve ties in favor of the shortest candidate producing a tied output. Hold when there are no candidates.
* **Unanimity.** Emit the per-item output only if every consistent candidate yields it and at least one survives.
* **Cost-sensitive vote.** Treat each consistent candidate as equally likely. Emit the plurality output if its estimated error probability is at most the specified hold cost. Hold otherwise, including on an empty candidate set. Compare measured loss with all fixed policies at hold costs 0.1, 0.4 and 0.8, with unit cost per incorrect artifact. These costs are illustrative, additive per item, and do not model the shared cost of a single batch question.

Report correct, incorrect, held, wrong among commitments and measured loss. Label disagreement, unsupported commitments that happen to be correct, and wrong unanimous predictions separately where applicable. Verify counterfactual observations, invariance after redundant evidence, explicit-field adherence, conservative consistency in-class, discriminative evidence and missing-rule behavior. No stochastic sampling or model/API calls.
