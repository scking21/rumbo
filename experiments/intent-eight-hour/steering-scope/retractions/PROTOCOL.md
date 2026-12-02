# Which correction does “undo that assignment” request?

The preceding live-queue experiment found that reversing a whole two-field update undid still-valid work in eight of eight cases. That trial always targeted the most recent operation. This research-only bounded model now asks what happens when an earlier assignment is retracted **after two intervening operations**, including explicit reaffirmations and rules that depend on another current assignment. This is a deterministic capability check, not a native-model or user-frequency estimate. Register before enumerating any cases.

## Finite plan space

A plan has three distinct jobs and three possible owners per job. Enumerate all 27 initial boards. First apply an absolute assignment to one job that actually changes its owner (six choices at every board), followed by every ordered pair from these 18 operations: set one of three job owners to one of three owners (nine), copy the current owner of another job to a target job (six directed pairs), or swap the owners of two distinct jobs (three unordered pairs). Include repeated and no-change operations. This yields 52,488 distinct three-operation traces. Assignment and copy target one field; swap targets both, including when the two current owners happen to agree. Preserve the concrete states after each actual execution.

## Three explicit correction meanings

Score each candidate against three separately reported endpoints. The field-repair request asks to put the named first job back with its original owner **now**, keeping every other final assignment. The concrete-retention request withdraws the first operation while retaining the concrete choices actually made for the targets of the two later operations, including deliberate no-change assignments; untouched jobs inherit their original values. The rule-retention request asks what allocations would have resulted if the first operation had never been given and the two later rules were evaluated in order on that corrected history.

Compare five fixed reconstruction policies: entire original board, live final board with the first field reset, replay only observed changed cells from later operations onto the original board, reapply later targeted concrete assignments including no-change targets, and replay the two original operation meanings. Some methods exactly implement one registered endpoint by definition. Such successes are a consistency check. Cross-endpoint failures and lost distinctions are the substantive outcomes. Use an independent representation to reconstruct endpoint states and verify full-board exact-match counts, wrong owner cells and per-class witnesses. Retain first observations and a reproducible exhaustive trace digest.

## What a diff-only log can identify

Group traces by all information available to an unusually favorable diff-only reader: the entire original board, the actual named first assignment, and each later executed before/after board. Original later instruction types and targets are unavailable. For each correction meaning report unique observation classes, how many have multiple gold final boards, how many traces they cover, and the optimistic maximum exact matches of a deterministic always-answer rule under this artificial uniform enumeration (sum of the largest target multiplicity in each group). The ceiling uses evaluator labels and is not a practical policy. Report separately how often the three meanings have one, two or three distinct results.

Preserve a reproducible stress bank for a later separately registered native test. Choose two disjoint traces per class by ascending SHA-256 of the canonical case identity, with no repeated initial board within a class when feasible. If an eligibility set is empty, report it. Use these ordered disjoint classes:
- reaffirmation: a later literal set explicitly reaffirms the first changed job at the moment it is applied, concrete-retention differs from changed-cell replay, concrete-retention equals rule-retention and differs from immediate field repair;
- three meanings: all three correction endpoints differ;
- derived owner: the two later operations include a copy or swap, concrete-retention differs from rule-retention, and the prior three-meaning class does not apply;
- common outcome: all three correction endpoints agree, withdrawal changes the final board and each later operation touches only jobs other than the first job.

Store signature counts, all methods, selected and minimal collision witnesses and a streaming digest over every trace. Provide an independent offline replay. No live state or products are modified. This formal alphabet does not resolve ambiguous human intent; it checks consequences after each meaning has been specified.
