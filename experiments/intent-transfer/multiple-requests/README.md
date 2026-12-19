# Counting the requests in one turn

On 2,199 MixSNIPS_clean test turns, classifying each accepted clause recovered the exact number and types of requested actions on **1,883 turns (85.6%)**. Applying a development-calibrated threshold to the same classifier's whole-turn scores recovered **1,347 (61.3%)**. The clause method was right alone on 597 turns and the whole-turn method was right alone on 61. The benchmark consists of recombined requests. Its 2,199 rows reuse 698 source requests.

A correct set of labels can still produce a wrong handoff. The clause extractor got the set right on 1,937 test turns. On 54 of those, it proposed too many instances of a correct type. In six separately authored shared-object requests it got both action types on five, yet none had the named object explicitly present in every corresponding evidence span. A handoff that preserves each action needs a way to associate that action with its target.

## What was measured

All four comparisons used the same seven-class scorer learned from 8,245 single-intent training texts. It weights words and adjacent word pairs by their association with each class. Top one and top two always return that many different labels. The calibrated whole-turn rule returns every label scoring at least 40% of the best class score. This fraction maximized exact type-set matches on 1,803 eligible development rows. The clause extractor uses punctuation, conjunctions and class evidence to divide the text, filters locally marked examples and exclusions, collapses exact surface repeats and returns one highest-scoring label per retained span. Individual clauses can receive the same label. The scorer never sees the original boundaries, slot annotations or gold test labels. [Protocol](PROTOCOL.md) · [Models](models.py) · [Threshold selection](selection.json)

| MixSNIPS_clean test | Exact type set | Exact action multiset | Missing actions | Extra actions | Turns missing an action | Turns adding an action |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single best | 423 | 423 | 2,297 | 48 | 1,776 | 48 |
| Fixed top two | 1,057 | 1,057 | 720 | 670 | 704 | 655 |
| Calibrated whole turn | 1,347 | 1,347 | 583 | 497 | 548 | 386 |
| Clause-scoped | 1,937 | 1,883 | 249 | 313 | 243 | 296 |

The denominator is 2,199 turns and 4,448 requested instances. A wrong label contributes one missing and one extra action. The multiset requires the correct multiplicity of each label. Neither metric requires the entities, parameters or execution order to be correct. [Per-ID ledger](predictions.json.gz) · [All metrics](results.json)

| Test subset | Turns | Single best exact | Fixed top two exact | Calibrated whole turn exact | Clause-scoped exact |
| --- | ---: | ---: | ---: | ---: | ---: |
| One requested action | 450 | 423 | 0 | 364 | 418 |
| Two requested actions | 1,249 | 0 | 1,057 | 749 | 1,056 |
| Three requested actions | 500 | 0 | 0 | 234 | 409 |
| Contains a reserved pair | 400 | 0 | 163 | 239 | 338 |

The last row overlaps the cardinality rows. The reserved pairs were playlist addition/music playback, weather/screening times, and restaurant booking/book rating. Each individual action appeared in training. No reserved pair appeared together in training or calibration. Within the 400 turns, clause extraction had 43 missing actions and 60 extras, compared with 136 missing and 60 extras for the calibrated whole-turn method.

## What the controls exposed

These 35 English probes were authored for the study, separately from the public corpus. Their author also designed the scope rules. They demonstrate behavior on specified cases and carry no population frequency or independent-reader validation. The table counts turns with exact action multiplicity. [Control texts and gold targets](controls.tsv)

| Control | Turns | Single best | Fixed top two | Calibrated whole turn | Clause-scoped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Distinct coordinated requests | 5 | 0 | 3 | 3 | 5 |
| “And” inside a single request | 4 | 4 | 0 | 3 | 4 |
| Same action, different targets | 5 | 0 | 0 | 0 | 5 |
| Restated request, one target | 4 | 4 | 0 | 3 | 4 |
| Explicit exclusion | 6 | 2 | 0 | 0 | 4 |
| Demonstration with or without a real request | 5 | 2 | 0 | 1 | 4 |
| Shared target or ellipsis | 6 | 0 | 5 | 1 | 5 |
| All controls | 35 | 12 | 8 | 11 | 31 |

- In official test row 00015, “which animated movies are playing in the neighbourhood and when” became two screening searches. Both returned the correct label, so set accuracy missed the extra action.
- In C10, the two restaurant bookings named different cities. Single-best had the right type and missed one booking. In C15, the repeated words “Play Soft Light” denoted one request. The clause extractor returned one instance.
- In C19, punctuation left “but don't add it to my playlist” as a clause starting with “but”. The scope rule proposed the expressly excluded operation. In C28, a comma separated “If I say ‘play Quiet Roads’” from the explanation that it was an example, yielding an extra playback.
- In C30, the output spans were “Play Violet Sky” and “add it to my workout playlist”. The two types were correct. The second span contains only “it”. The direct-support test requires a distinct correctly labeled span containing the named target for every action. No coreference model was used, and a reader with the full turn can resolve this example. C33 shows the opposite direction, where “Find” precedes the shared object in “rate the novel Paper Kingdom”.

## Split integrity and the limits of transfer

The publisher's cleaned official files contain 39,776 training, 2,198 development and 2,199 test turns. We reconstructed the original SNIPS text components uniquely for **all 44,173** using the published labels only during data preparation. Every row lists its component labels in alphabetical order, and every official multi-intent row has distinct labels. There are four literal joiners between components. These regularities favor methods that detect conjunctions and limit the benchmark's coverage of repeated actions, shared entities and realistic discourse. [Primary dataset](https://github.com/LooperXX/AGIF/tree/6a4b26bef10abd626ef37f5c2bc16e18ca31762f/data/MixSNIPS_clean) · [Split audit](split-audit.json)

We kept the complete test split. Seven development turns shared a source component with test and 388 more contained a reserved pair. Of 8,277 candidate training singletons, 32 shared a component with eligible development or test. Exact normalized upstream component strings and their source row identities are disjoint across the resulting splits. Similar paraphrases can still occur. The packaged input maps each component ID to its literal text, class and original one-based file row IDs. Split structure was inspected before writing the protocol. The method and local controls were frozen before the evaluation run. [Offline input](inputs.json.gz) · [Preparation](prepare.py) · [Design hashes](DESIGN.sha256)

In a paired order check, all 1,749 multi-intent test turns were rebuilt both forward and backward with the same “and then” separator. The clause method was exact on the same 1,488 rows in each direction and changed no predicted multiset. The calibrated whole-turn rule changed its predicted multiset on 26 rows and was exact on 991 forward and 986 reversed. Word pairs at clause boundaries can change the whole-turn score. This check does not establish accuracy on natural order-dependent instructions. The experiment measures label extraction for seven English intent labels, with no live tool calls, independent user study or production-model comparison.

## Reproduce

Python 3.12.14 was used. The programs depend only on the standard library. Run these commands from this directory. Replaying the bundled inputs is offline.

```bash
result_dir=$(mktemp -d)
python run.py --out "$result_dir"
cmp results.json "$result_dir/results.json"
cmp predictions.json.gz "$result_dir/predictions.json.gz"
python score.py --out "$result_dir/rescored.json"
cmp results.json "$result_dir/rescored.json"
```

To rebuild the data as well, download the six pinned primary-source files into an empty cache. Each file is SHA-256 checked before use. The supplied analysis input retains the text needed for fitting and scoring. The upstream token-slot annotations remain available from the pinned repository.

```bash
source_dir=$(mktemp -d)
result_dir=$(mktemp -d)
python prepare.py --cache "$source_dir" --out "$result_dir"
python run.py --inputs "$result_dir/inputs.json.gz" --out "$result_dir"
for artifact in inputs.json.gz split-audit.json predictions.json.gz selection.json results.json
do
  cmp "$artifact" "$result_dir/$artifact" || exit 1
done
sha256sum -c SHA256SUMS
```

The prediction ledger contains 2,199 official rows, 3,498 paired order controls and 35 local probes. For each it records the original ID, text, expected actions, four predictions and the clause extractor's evidence. The official corpus, transformation controls and local probes have separate denominators. Repeated source atoms make row-level independence assumptions unsuitable.

## Source attribution

Libo Qin, Xiao Xu, Wanxiang Che and Ting Liu. 2020. *AGIF: An Adaptive Graph-Interactive Framework for Joint Multiple Intent Detection and Slot Filling*. Findings of EMNLP, pp. 1807–1816. The AGIF repository distributes MixSNIPS_clean and its SNIPS text files under a repository-level GNU GPL v2 license. The derived offline data and ledger retain this notice and a copy of the upstream license. [Paper](https://aclanthology.org/2020.findings-emnlp.163/) · [AGIF revision](https://github.com/LooperXX/AGIF/tree/6a4b26bef10abd626ef37f5c2bc16e18ca31762f) · [Upstream license](UPSTREAM-LICENSE.txt)

Alice Coucke et al. 2018. *Snips Voice Platform: an embedded Spoken Language Understanding system for private-by-design voice interfaces*. arXiv:1805.10190. The upstream Snips benchmark provides its source dataset under CC0 1.0. The seven labels cover adding to a playlist, restaurant booking, weather, music playback, rating a book, searching creative works and checking screenings. [Paper](https://arxiv.org/abs/1805.10190) · [Snips benchmark](https://github.com/snipsco/nlu-benchmark/tree/b86ac7f1577868c42158d0dec77db50956046696) · [CC0 text](SNIPS-LICENSE.txt)
