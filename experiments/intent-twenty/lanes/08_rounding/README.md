# Rounding a statement

An independent Codex research agent authored this lane. It tests whether a request for fewer decimal places should change a statement's appearance, individual ledger entries, the posted total after exact addition, or the posted total computed from the printed entries.

Each case starts with three to seven signed four-decimal entries and a posted total equal to their exact sum. Receivables, energy, time and consignment statements supply different line items. The generator varies precision, starting print settings, credits, near ties, exact ties, rounding convention, standing procedure and request wording. Some requests preserve the source entries while leaving the treatment of the total open. Others quote an earlier instruction with a different precision and operation. A configured procedure can settle an unspecified choice if it respects the request. Absent such a procedure, the public close policy calls for clarification when alternatives change the outcome. If all permitted treatments produce the same snapshot, the statement can proceed.

The baseline routes the full text through explicit accounting phrases, reads the requested precision, checks the saved procedure and recognizes already-rounded entries. The candidate isolates the current instruction, recognizes additional language about posting and addition, and compares the actual outcomes of all still-permitted operations before asking. Both readers use the same signed integer posting engine. An independent Decimal oracle uses the generation brief and procedure to construct the reference snapshot. Both methods must match the action, every four-decimal stored line, posted total, every printed line and printed total. Clarification retains the starting snapshot.

## Evaluation

Seeds 0 through 2047 gave 2,048 distinct public cases. The baseline matched 1,703 of 2,048. The candidate matched 2,018. On superseded requests the scores were 157 and 280 of 280, respectively. On idiomatic wording they were 57 and 245 of 275. All candidate errors in that run involved a metaphor for rounding the final posting. A separate check compared the integer rounding function with Decimal on 1,200 signed on-grid, near-tie and exact-tie inputs across both conventions.

For a small hand check, the three ledger values were 1.2450, −0.0150 and 1.2450. At two places with half-even ties, display-only produced a stored total of 2.4750 and a printed total of 2.48. Rounding the final posting produced 2.4800 and 2.48. Replacing the entries or adding their printed figures produced 2.4600 and 2.46, with different stored lines. Both readers matched six of seven independently phrased requests covering these four treatments, clarification and an explicit default. Both missed “Show two decimal places on the slip. Leave both journal entries and settlement untouched.”

## Scope

This is a bounded English-language synthetic snapshot task. More rows and different values generate new financial evidence while the language comes from a finite set of patterns. Neither reader uses a language model. The experiment excludes tax allocation, cash increments such as 0.05, localized punctuation, ongoing formula changes and unrelated worksheet edits. Results measure the authored distribution and exact output contract.
