# Paired native reader experiment

Read [RESULTS.md](RESULTS.md) for outcomes. The frozen design and the verbatim policy instructions are in [protocol.md](protocol.md) and [prompts.json](prompts.json). The assignment table maps masked case and desk identifiers back to the author and matched family.

## Replay from this directory

Run with Python 3.11 or newer.

```sh
python replay.py
```

The replay checks the preregistered file hashes, each author's original case and key hashes, and each raw receipt hash. It rebuilds masked packets and assignments in a temporary directory and checks that replayed scores match the archived output byte for byte. The raw first responses are in [collection/receipts](collection/receipts). The per-case decisions, cited turns, authors' reasons and ASK wording are in [scored/choice-evidence.tsv](scored/choice-evidence.tsv). Direct matched-arm comparisons are in [scored/paired-evidence.tsv](scored/paired-evidence.tsv). Family-level scores are in [scored/family-counts.tsv](scored/family-counts.tsv). The Python table generator can regenerate those three TSVs from the archived JSON.

To repeat the live reader collection, build packets into a new directory and launch a fresh native collaborator for each of the eight packets with conversation forking disabled. Use the exact desk template in prompts.json and fill in the absolute packet and receipt paths. Each reader must write its first response using exclusive creation. The ordinary and evidence cases and presentation order coincide within each matched pair of desks. After eight receipts, seal the new collection, then score it against the source keys. A live rerun can produce different model answers.

For the join used by other studies, [normalized.jsonl](normalized.jsonl) contains sixty-four rows keyed by origin, author case ID and policy. Both predictions and gold use the author's original A/B order. The following commands recreate the supplementary citation audit and a separate copy of the normalized join.

```sh
python pivot_citations.py .
python export_normalized.py scored/decisions.jsonl /tmp/native-normalized.jsonl
cmp normalized.jsonl /tmp/native-normalized.jsonl
```
