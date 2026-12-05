# Independent reconstruction

The audit recovered 96 of 96 joint successes from each masked panel. Every contrast had 24 cases correct on both sides, with zero gains, losses or joint failures. With the full conversation, each prompt appropriately moved from verify to report on the same six cases. All 192 cited excerpts matched their named source, and 168 were whole-source quotations.

## Replay

From the study directory, run the following with Python 3.9 or later. The scripts use only the standard library.

```sh
python -B independent/replay.py --out /tmp/semantic-audit
cmp independent/count-receipt.json /tmp/semantic-audit/count-receipt.json
cmp independent/source-receipt.json /tmp/semantic-audit/source-receipt.json
```

Add `--details` to write the paired results for each case and pair, raw grade flags mapped to case and arm, citation checks, disagreements, and packet reconstruction checks. To use a separate checkout or a copy of the data, pass `--study PATH`. Each invocation appends its UTC start and finish, elapsed time and pass/fail status to `audit-log.jsonl` in the output directory. The retained `execution-receipt.jsonl` documents the auditor's original checks and the verified portable replay.

## Evidence and assumptions

The audit reads the protocol, literal prompts, registration, author cases and gold, author validation, assignment, desk packets and packet freeze. It compares each packet to a fresh construction, tests all crossings of cases, arms, desks and pairs, and matches each item quote to one user turn. Scene-specific predicates in `audit.py` test whether the evidence actually links the named subject, scope and answer. The auditor saw the authored answers during that check. The predicates apply to these twelve projects.

After receiving the two closing hashes, the auditor joined each raw reader response to two separately masked grades. The reader and judge outcome manifests cover the returned bytes. The pre-grading judge packet register covers the alias assignment. The coordinator confirmed its broadcast digest. The audit checks that digest, the assignment bytes and the names of the four registered judge packets. It did not open the judge cards. The protocol records the intended session separation. The hashes establish the identity of the retained data.

The protocol defines joint success by the correct report or verify decision, a correct scoped answer or an identified gap as appropriate, and the absence of unsupported assertions and wrong work. The two panels keep independent grades. The audit separately counts foregone-answer flags and their overlap with successful rows. For citations the audit tests the submitted nonempty, case-sensitive substring against the named item’s quote or the named turn’s content. A whole-source citation also equals that entire text. Word counts use whitespace splitting. The audit used the specified inputs throughout, with no access to the study runner or its score and comparison files.
