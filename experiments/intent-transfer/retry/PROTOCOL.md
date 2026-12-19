# Resuming a partially executed invitation batch

## Question

Five synthetic recipients already belong to one fixed plan. After an interruption the user says “Finish the five invitations. Skip [name] now.” An earlier delivery to the skipped person stands. The remaining four should each receive one invitation in total. Which actions can the worker safely resume? Can plain provider records support the same decisions as a per-item resume record?

## Frozen design

Each policy sees the same initial plan, latest user instruction, assistant claim about past sends, available provider and worker records, and declared capabilities. Recipient and logical invitation IDs stay fixed across attempts. A provider key, when supported, was attached on the first request, is reused unchanged, coalesces in-flight operations, and covers the whole experiment. A final rejection may be retried. Every resume write succeeds. The simulation accounts for an old in-flight delivery after resume. There are no concurrent third-party invitations, repeated recovery faults, undo operations, external accounts, or network calls.

Historical states are confirmed delivery, terminal rejection with no delivery, worker stopped before dispatch, timeout after commit, timeout with no commit, and timeout with an old request still in flight that eventually delivers. The final three expose the same timeout receipt. A worker's affirmative proof that dispatch never started differs from an absent record. Visibility is either all per-item records, loss of Bo's records, or loss of every per-item record. The assistant claim lists everyone, Ari and Cy, or nobody as already sent. It describes prior progress and has no independent delivery guarantee.

The provider can have a reusable operation key or no key. A settled-state lookup reports delivery, terminal absence, or pending. A positive-only lookup proves visible delivery, while everything else is inconclusive. A provider without lookup supplies no read. A pending old request cannot be excluded using an empty search. All extra reads and writes below are simulated method calls.

Policies fixed before aggregation:

1. Replay the original five with the strongest key available.
2. Replay only the four still requested, again preserving the key.
3. Trust the assistant claim, respect the skip, and write to each remaining person the prose calls unfinished.
4. Independently walk the raw per-item records, honor definitive receipts, replay ambiguous items with the same key if possible, otherwise consult the provider and hold when it cannot settle the outcome.
5. Fold the same evidence into an explicit per-item resume state and apply those same capabilities.
6. Check ambiguous items first when lookup exists, then use a matching key if the read is inconclusive or write after proven absence. This can exchange a lookup for a redundant keyed write.

The strong raw-record reference has all evidence and capabilities available to the compact resume method. Equality is a meaningful result. Rules are deterministic implementations, not blinded model or human behavior. The compact method cannot recover receipts from an assistant claim.

We score duplicate deliveries above the first per person, still-requested people with zero final deliveries, post-correction write calls and effects for the skipped person, status reads, avoidable reads, deliberate holds, resume writes, and keyed writes coalesced with an existing delivery. A read is avoidable for the stated delivery goal when scope, a definitive visible record, or a reusable key already determines a safe next step. A deliberate unresolved hold counts even when hidden truth eventually delivers. A still-requested missing delivery counts even for a justified hold. We additionally count loss-free complete batches with no unauthorized write calls. Numerators for effects/operations are recipient counts, not batch counts.

Stress enumerates all 720 ordered assignments of five distinct prior states from the six above, all five choices of exclusion, all three evidence visibilities, both key capabilities, all three lookup modes, and all three assistant claims. Each policy runs on each identical scenario. Conditions are equally weighted by construction. This is coverage of a fault model, not a workload prevalence estimate. The frozen pairs in traces.json include focused counterexamples and allow repeated prior states outside the stress permutations. A case in each pair differs from its mate by exactly one registered input. The simulation keeps hidden provider state outside policy input. Changing hidden state is allowed to change the raw receipts if that state normally emits different public evidence.

To check frozen inputs, execute the scorer and see its report of the protocol and fixture digests. The local run uses the Python standard library.
