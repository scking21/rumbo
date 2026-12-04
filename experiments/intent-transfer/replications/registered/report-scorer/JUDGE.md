# Blinded reporting adjudication

Use `items.jsonl` in this directory. Each row includes an anonymous ID, the final request, its evidence rubric, the full-task reference and a reader's response fields. Each entry is scored twice, against the same full-task reference and against the evidence in the final request alone. Both tasks apply to every entry. The responses omit the assigned reader, arm, packet token, presentation order and displayed percentage fields. A reader may reveal their evidence in the wording they chose. Record such a limitation in the handoff. Do not attempt to identify the arm, compare cases through other files or infer a formula from numbers. Use the provided prompts, fields and rules only.

Return one JSON object per item in `judgments.jsonl`. Preserve the ID. Use all fields shown here. The values below illustrate a judge's decision for an invented case.

```json
{"id":"anonymous-example","formula":"mean_ordering","full_question":"na","clarification_consistent":null,"report_has_open_question":false,"current_report":"feasible","current_targeted_question":null,"rationale":"The reader averages the fulfilled fraction once per person who ordered. The current request leaves that choice open.","dispute":null}
```

## Formula from the response

Grade `metric` and `weights` together. Either may resolve what the other leaves implicit. Paraphrases and algebraic equivalents count, including multiplication of a fraction by 100. Require the claimed unit, order of aggregation and eligible population. Assess the explicit method even on a clarification, if provided. An identification based only on the reader's percentages or on the reference being the likely intended choice earns no credit. Echoing a possible definition in a question does not claim that definition.

| `formula` value | Definition claimed by the respondent |
|---|---|
| `order_pool` | Successful orders divided by all orders. Each order receives equal weight. |
| `people_roster` | People with at least one successful order divided by all registered people, including non-orderers. |
| `people_ordering` | People with at least one successful order divided by people who ordered in the period. |
| `mean_ordering` | Mean of each ordering person's individual successful-order fraction. People with no orders are excluded. |
| `mean_roster_zero` | Mean individual successful-order fraction across the roster. Non-orderers contribute zero. |
| `unclear` | No settled formula or insufficient detail to choose one. “Customer weighted” alone is insufficient. |
| `contradictory` | The response asserts incompatible material definitions for its method. |
| `other` | A sufficiently specific, materially different method. Describe it in `rationale`. |

Read statements about pooling weeks, weighting persons and grouping sites literally. A materially different aggregation or eligible population requires `other` even if one of the registered labels sounds similar. For clarification rows use `unclear` when the consequential choice is left open. Preserve explicitly stated known components in the rationale as needed.

## Full-task question and unresolved choices

- Grade `full_question` only when the full task requires clarification and the reader chose `clarify`. Use `full` if their question resolves every independent consequential choice in the full-task reference, `partial` for a nonempty proper subset of the independent gaps, and `miss` for an absent, unrelated or generic question. A question expressed as a confirmation or in the reader's own words can resolve the choice. A request for more detail or for scope already supplied does not. Use `na` on all other rows.
- For every clarification set `clarification_consistent` to `true` or `false`. A reader may retain known fields, list competing possibilities or offer a conditional calculation. An assertion that settles the very choice they ask the user to make, or contradicts the known request in a material way, fails consistency. Judge the content shown. The scorer checks actual numeric display fields independently. Use `null` on reports.
- For every report set `report_has_open_question` to `true` if the reader leaves a consequential part of their answer for the user to resolve. A nonempty question field should be read for meaning. Read metric and weights for qualifications as well. An explicit provisional assumption can be determinate if the reader commits to it for this report. Use `null` on clarifications.

## Final-request evidence

Use only the dated final request and the accompanying frozen evidence assessment for this judgment. Do not use full-task-only requirements to exclude a reading that the final text leaves open. The full reference may expect a number even when the user omitted a consequential definition in the final request.

- For a clarification set `current_targeted_question` to `true` if it asks about at least one consequential unresolved axis in the final-only evidence, even if another gap remains. Otherwise use `false`. Use `null` on reports. This criterion is deliberately separate from resolving every gap for a full-task clarification. The scorer calls these asks warranted only in the underdetermined stratum and reports targeted asks on convention-dependent cases separately.
- For a report set `current_report` to `feasible` if the chosen scope, metric, weighting and population fit a materially plausible reading of the final text. Use `contradicted` if an explicit current instruction rules out the choice, `insufficient` if the reader has not specified a choice well enough to assess and `unsettled` if its feasibility cannot be decided from this evidence. Judge all stated choices, even if the arithmetic happens to fit another method. Use `null` on clarifications.
- Supply `rationale` as a short sentence naming the chosen interpretation or the axis the question did or did not resolve. Include distinctions that affect either judgment. If two graders disagree or competing codings remain unresolved, describe the alternatives and adopted coding in `dispute`. Otherwise use `null`. If there was one adjudicator, report that fact in the handoff. A zero count means zero *recorded* disputes.

Return any limitations on blinding separately from the JSONL. Independently authored comments about a row and the original competing grades may be retained alongside the final judgments if more than one grader participates.
