# Selecting a showcase shortlist from an organizer’s request

A replacement parser recovered **17 of 22** fresh shortlist decisions. The original baseline and candidate raised an exception on all 22. The repair uses the original candidate to select proposals once it has interpreted the request. Its five misses show where that interpretation still breaks down, including a request where “the whole group” referred to tied proposals and the parser treated it as a reference to all tracks. [Predictions and exceptions](predictions.jsonl) · [Counts and paired outcomes](summary.json)

| Frozen method | Exact action and payload | Incorrect action returned | Exception |
| --- | ---: | ---: | ---: |
| Original baseline | 0/22 | 0 | 22 |
| Original candidate | 0/22 | 0 | 22 |
| Replacement parser with original candidate executor | 17/22 (77.3%) | 3 | 2 |

For the repair compared with either original, 17 cases became correct, zero became incorrect, and both missed the same five. The repair returned 12/16 selections, 2/3 tie questions and 3/3 shortfall reports exactly. Both originals call a shared parser that looks for a digit followed elsewhere in the request by specific track and metric phrasings. On 16 requests the digit match failed. On the other six the track match failed. Neither executor reached the selection step on this set. [Per-case outputs](predictions.jsonl) · [Complete paired counts](summary.json)

## What the test measured

An independent agent authored 22 new proposal tables, requests, reference actions and rationales. The author received the public rules and three development demonstrations. These rules make slot capacity firm, require the smallest feasible qualifying group for a minimum, ask before splitting a tie without a tiebreaker, and specify ascending ID order for reporting. Each request selects eligible proposals from one track or takes a global cut and then removes other tracks. A second agent independently derived the same action and payload on all 22. The author sealed the cases before scoring. The scorer verified the sealed files and frozen parser first, then passed only each public case to each method. [Author instructions](author-format.json) · [Holdout and reference rationales](sealed/holdout.json) · [Seal receipt](sealed/holdout-receipt.json) · [Independent decisions](sealed/check.json)

The repair identifies a count, minimum or cap, track, order of filtering and ranking, metric, score direction, and cutoff tie policy. It renders those fields in the vocabulary the original candidate accepts and uses that candidate’s existing executor. This follow-up changes the wording and proposal tables together. It measures full decisions on one deliberately constructed set. The 22 cases come from one author and share the same domain and desk rules. Generalization to production requests and model inference time remain unmeasured. This supplemental study contributes zero seconds to the timed campaign. [Frozen parser](model/model.py)

During development the repair matched 3,000/3,000 generated references and recovered eight previously published rewrites the original candidate had missed. Both sets were available to the developer. Eight additional hand checks covered expected actions, and five checked explicit parse failures. Only the new 22-item set was held out for the scores above. [Development checks](model/dev_check.py)

## Examples behind the score

- **An expanded tie that fits, item 10.** The organizer asked for the top two mobility proposals and allowed others tied for second to come along. Impact scores were 94, 86 and 86, and there were four slots. The repair selected all three IDs, P375, P706 and P939.
- **A tie that exceeds capacity, item 11.** Two climate seats were available. The cheapest eligible proposal cost 23, followed by two at 28. “Provided we can seat the whole group” applied to the tied climate proposals. The repair inferred a global shortlist, admitted an out-of-track proposal costing 12 into its initial cut, and returned only P428 after filtering. The reference asks the organizer to choose between P267 and P591.
- **A global cut followed by a track restriction, item 15.** “Take the 4 cheapest submissions across this entire sheet” placed education proposals P685 and P591 in the top four. Asked to remove the other tracks, the repair instead ranked within education and added P420 and P820.
- **A clear tiebreaker missed, item 20.** With “Earlier filing wins any ties,” the earlier mobility proposal wins third place in the global cut. Filtering then leaves the single health ID P836. The repair asked about the tied pair P669 and P733.
- **Two requests produced exceptions, items 13 and 21.** The repair did not map “smallest bills” to the cost column. In “For this one … Choose the lowest-cost 2,” it read the incidental “one” as a second quantity. The references select P286 and P687 on the first request and P445 and P803 on the second.

The raw records include the complete reference action, each returned action or exception, and the repair’s parsed fields when available. Item numbers are one-based positions in the sealed holdout. [Per-case outputs](predictions.jsonl) · [Full tables and requests](sealed/holdout.json)

## Replay

From this directory in the published experiment tree, run the following with Python 3.10 or newer. The recorded run used CPython 3.12.14. The default command verifies the frozen input and code hashes and regenerates both result files in memory for a byte-for-byte comparison. It prints the three scores.

```sh
python3 -B replay.py
```

The runner searches enclosing directories for `lanes/02_topk/experiment.py`. To verify a detached copy, pass the path to that file in the original experiment checkout. To write fresh result files, add `--output` with a destination directory.

```sh
python3 -B replay.py --lane /path/to/experiments/intent-twenty/lanes/02_topk/experiment.py
```

To repeat the development checks from the published tree, run `python3 -B model/dev_check.py`. The development script also reads the previously published transfer materials from the enclosing experiment.
