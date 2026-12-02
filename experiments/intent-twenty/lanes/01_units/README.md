# Attachment size limits

A transfer desk must return exactly one disposition for a manifest of byte counts and one or two size conditions. The available decisions are `release`, `hold`, and `clarify`. The public desk card defines two possible readings for an unqualified scope and a bare prefix. A clarification is correct only when permitted readings change the disposition. An explicitly violated companion rule can settle an otherwise ambiguous submission.

## Readers and evidence

`experiment.baseline(case)` extracts common per-file and total expressions, converts decimal and binary prefixes with exact arithmetic, distinguishes ordinary strict and inclusive bounds, checks every resolved condition, and asks about unresolved scope or units. `experiment.candidate(case)` extends the scope and threshold vocabulary, then tests the whole decision under the possible unit conventions, scope choices, and unresolved endpoint inclusion. Both readers see the same conditions and byte counts. Neither consumes the slice, seed, generating specification, or answer key.

The generator samples integer or quarter-unit limits, explicit decimal and binary prefixes, written-out or abbreviated units, per-file or whole-submission constraints, two through six named attachments, and independent byte manifests. Some submissions place a manifest exactly on a threshold, one byte to either side, or between a decimal and binary threshold. Other submissions guarantee disagreement or agreement under alternative readings. Joint conditions are shuffled. A separate integer oracle scores the latent specification before the reader sees the wording. It reduces strict conditions to their largest admissible integral byte count. The ten families are balanced by seed residue. Names are incidental to decisions.

## Development and stress results

Seeds 0–9,999 yielded 10,000 distinct public inputs. Exact disposition was correct on 7,509 cases for the baseline and 9,737 for the candidate. Both readers agreed with the oracle on every ordinary explicit limit, strict and inclusive edge, explicit SI/IEC gap, explicit conjunction, disagreeing omitted scope, and joint ambiguous case in this run. On 1,000 shorthand cases the counts were 509 and 1,000. On 1,000 agreeing ambiguous-scope cases the counts were 0 and 1,000. On 1,000 shifted phrasings the counts were 0 and 737.

Running `python handcheck.py` compares both readers with 14 independently stated expected dispositions. The baseline got 8 and the candidate got 11. Both missed a negated strict comparison, an unseen expression for summation, and an unseen threshold verb. The candidate resolved an adverse-event trigger at equality and two ambiguous but invariant decisions that the baseline missed.

These are deterministic, co-designed readers and synthetic conditions. The shift family uses a separate renderer and supplies an authored language stress test, without independent collection or model training. Repeated seeds and file names do not establish the diversity of real transfer policies. The study assumes byte-valued quantities, additive sizes, whole manifests, and conjunction. It does not cover bit rates, compression, unknown attachment sizes, overrides, or general negation. The hand cases and shifted renderer demonstrate the limits of phrase matching.
