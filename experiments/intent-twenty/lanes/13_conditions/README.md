# Lane 13 · Permission under incomplete evidence

The user supplies rules, a checklist marked yes, no or unknown, and one or two choices in preference order. The requested response selects the first explicitly permitted choice, rules out all choices, asks about a pivotal missing fact, or says the rules leave the matter open. For example, “You may use the locker only if the code is valid” leaves permission open when the code is valid. A confirmed alternative takes priority over a clarification.

Both policies parse direction, polarity, fronted clauses, conjunctions and disjunctions. The baseline defers a compound condition whenever any operand is unknown. The candidate checks whether a known operand already determines the result. With “Do not collect the parcel unless the depot is open and the label is legible,” a closed depot rules out collection even if label legibility is unknown.

The generator varies the domain, clause forms and order, preference order, distractor choice, checklist order, facts and missing evidence. One generated rule governs each choice. The oracle independently enumerates completions of the relevant facts and truth-table models of permission. A fact is pivotal if changing its value while fixing all other facts can change the set of permitted answers. Exact dictionary equality scores the answer and, when applicable, its named choice or checklist statement. Neither policy receives the generator's rule representation or slice.

## Development check

Seeds 0–2047 yielded 2,048 distinct public cases. The baseline matched 1,655 and the candidate matched 1,899. Both matched all 222 simple biconditional controls. On the partially observed compound slice the counts were 116/221 and 221/221 respectively. On the two-sentence shift they were 89/242 and 93/242. Seed 3 asks about either of two facts in a second sentence. One is known to hold, yet both readers return open because they lose the reference.

Running `python -B hand_check.py` checks 14 hand-written expected outcomes without calling the generator. The baseline matched 11 and the candidate matched 13. Both missed the cross-sentence item.

The two deterministic interpreters share a controlled-English parser. The study isolates partial evidence evaluation and does not measure an LLM or estimate how people normally interpret “unless.” The user's instructions explicitly select a literal, open-world reading. Multiple interacting rules for one choice, nested exceptions, conversational follow-ups and arbitrary paraphrases are outside the generator.

Authored by the dedicated lane 13 research subagent.
