# When should a handoff reader reopen the original conversation?

An offline simulation paired two handoff decisions and an independent ordinary full-history decision on each of 32 synthetic editing tasks. Each decision selected one of two edits or asked for clarification. The author defined the correct choice for each task.

Both handoff readers scored 32/32. Reopening on ASK consulted the original conversation on 10/32 cases. All ten questions were already appropriate, and the full-history reader also chose ASK on all ten. The two handoff readers agreed on every case, so a disagreement trigger never fired. [Results and cost sensitivity](RESULTS.md)

## Offline replay

Keep this directory next to the published `native` and `handoff` study directories. From here, run the following command with Python 3.11 or newer. It rebuilds the two normalized choice files from the archived first responses in temporary copies, validates the common source transcripts and keys, then checks the joined metrics and 256 policy-by-task rows byte for byte.

```sh
python replay.py --from-receipts
```

For a fast check against the normalized inputs alone, run `python replay.py`. Use `--native PATH --handoff PATH` to provide normalized JSONL files in a different layout. The receipt check expects the full source study bundle in the same directory as each specified file.

The accounting checks cover paired gains and losses, missing results, disagreement triggers, and the two unsupported-action categories. Run `python -B test_replay.py` to verify those cases.

The analysis plan defines four dispatch rules. The metrics record every intersecting ID, the missing outcomes, input hashes, paired changes, error classes, and costs by starting handoff and author. The row table shows the initial, alternative, full-history, and final decision for each policy on every task. [Protocol](PROTOCOL.md) · [Metrics](metrics.json) · [Individual rows](rows.tsv) · [Full-history study](../native/) · [Handoff study](../handoff/)

## Scoring conventions

The join key is the author and that author's original task ID. Both studies undo their own randomized action ordering before the join. A selected reread replaces the handoff decision with the independent ordinary full-history decision. For the disagreement trigger, the two decoder dispositions must both be present and differ. For the ASK trigger, the starting decoder must have explicitly selected ASK.

An absent prediction remains missing when its policy selects that source. It scores zero in the denominator and is counted separately from questions and unsupported actions. Reopening still counts as a cost if the selected full-history result is absent. Every prediction used here was present. A disagreement policy requires both handoff generations and decoder judgments even when it triggers no rereads. The protocol assigns a cost only to rereading.
