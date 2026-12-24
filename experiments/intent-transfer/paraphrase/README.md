# When similar statements describe different relations

An English sentence pair can preserve the words while changing who did what to whom. On 7,965 held-out PAWS-Wiki pairs, adding relative word order and local attachment cues to a trained word-order baseline recovered 524 additional legitimate paraphrases at the primary operating point. The difference in erroneous merges was small, 237 against 243. Both exceeded the 5% development false-merge ceiling on test.

The two errors carry different costs in an intent record. Keeping a paraphrase separate leaves redundant records to reconcile. Merging a changed relation can erase evidence of two different requests. PAWS measures sentence equivalence. It contains no Rumbo records, actual permission decisions, user corrections, chronology or summaries, so these results cannot establish the error rate of automatic merging in Rumbo.

## Held-out decisions

Training used 49,259 eligible pairs. Thresholds were selected on 7,983 development pairs, including 4,458 labeled different and 3,525 labeled equivalent. The test denominators are **4,452 different-meaning pairs** for erroneous merges and **3,513 legitimate paraphrases** for missed merges. Merge precision uses all predicted merges as its denominator. Each model has its own development-selected threshold. The 5% rows are the prespecified primary comparison.

| Model | Dev rule | Dev false merges | Test false merges | Test missed paraphrases | Correct test merges | Correctly kept separate | Test merge precision |
|---|---|---:|---:|---:|---:|---:|---:|
| Bag | 1% cap | 43 | 27 (0.61%) | 3,495 (99.49%) | 18 | 4,425 | 40.00% |
| Bag | 5% cap | 221 | 168 (3.77%) | 3,344 (95.19%) | 169 | 4,284 | 50.15% |
| Bag | Balanced accuracy | 2,561 | 2,469 (55.46%) | 1,175 (33.45%) | 2,338 | 1,983 | 48.64% |
| Word order | 1% cap | 44 | 46 (1.03%) | 2,485 (70.74%) | 1,028 | 4,406 | 95.72% |
| Word order | 5% cap | 222 | 243 (5.46%) | 1,641 (46.71%) | 1,872 | 4,209 | 88.51% |
| Word order | Balanced accuracy | 625 | 601 (13.50%) | 1,116 (31.77%) | 2,397 | 3,851 | 79.95% |
| Order and attachment | 1% cap | 44 | 51 (1.15%) | 2,332 (66.38%) | 1,181 | 4,401 | 95.86% |
| **Order and attachment** | **5% cap** | **222** | **237 (5.32%)** | **1,117 (31.80%)** | **2,396** | **4,215** | **91.00%** |
| Order and attachment | Balanced accuracy | 556 | 591 (13.27%) | 566 (16.11%) | 2,947 | 3,861 | 83.30% |

At 5%, the candidate and word-order baseline both merged 1,768 legitimate paraphrases. Only the candidate merged 628, and only the baseline merged 104. For different-meaning pairs, the candidate avoided 98 baseline errors and introduced 92 errors. The 6-error net difference alone would hide that turnover. A 1% development ceiling changed the candidate's result to 51 false merges and 2,332 missed paraphrases. An empirical threshold cannot guarantee a future false-merge ceiling. [Full thresholds, confusion counts, and paired decisions](results.json)

On the prespecified **identical token multiset** slice, 403 pairs changed meaning and 141 preserved it. The candidate merged 11 changed meanings and 83 legitimate paraphrases. Word order alone merged 7 and 62, and the bag baseline merged 2 and 2. The candidate's coverage gain on this slice cost four additional erroneous merges. The supervised bag scores vary across pairs even when both members have identical bags because the lengths and token-type counts can differ between pairs.

## Decisions behind the counts

These are illustrative held-out pair IDs at the 5% operating point. The numbers in parentheses are the word-order and candidate scores, respectively. Their thresholds are 0.675317 and 0.714468.

| Test ID | Label | What the decisions preserved or lost |
|---|---|---|
| 75 | Different | Both merged an account of Japan investing in China with one describing China investing in Japan. Most of the surrounding sentence and its word order survived the reversal (0.902172, 0.869617). |
| 68 | Different | The baseline kept the pair separate. The candidate merged two biographies even though the second removes the locations associated with birth and death (0.283747, 0.826691). |
| 11 | Paraphrase | Rephrasing the location of a copper mine in Peru's Loreto region moved the regional name. The candidate merged it, and the baseline missed it (0.170319, 0.752726). |
| 192 | Paraphrase | The baseline merged a report of a guru's enlightenment with its tense and wording variant. The candidate kept them separate (0.736629, 0.686828). |
| 23 | Paraphrase | Both missed an ownership statement that moved the owners and their vehicles to different places in the sentence while preserving both assignments (0.157155, 0.434080). |

The investor reversal in test 75 supplies a concrete adversarial case for duplicate detection. A pair of user statements can also differ in timing, speaker or authorization even when their underlying propositions match perfectly. None of these classifiers observes those fields.

## Design and split integrity

The models use nested, symmetric numeric features and the same histogram gradient-boosting classifier. The bag model sees multiset overlap, length, repetition, capitalization and number-token counts. The word-order baseline adds contiguous 2–4-gram overlap, longest common subsequence, common prefix/suffix and matched block lengths. The candidate adds skip pairs, relative order among shared unique tokens, and the neighboring content words attached to common prepositions, verb-like words and negation. Those lexical cues can miss a relation spanning a clause. The comparison tests the added features as a group. It cannot attribute the gain to any single cue. All models use 150 iterations and one fixed configuration, with no external text, pretrained weights or test tuning. [Prespecified protocol](PROTOCOL.md) · [Feature definitions](features.py)

We compared unordered pairs after case-folding and whitespace normalization. No normalized sentence or unordered pair occurred across official splits. Within each split we removed repeated rows and all members of label-conflicting duplicate groups. The official train/dev/test sizes of 49,401/8,000/8,000 became 49,259/7,983/7,965. On test, 21 rows were redundant same-label duplicates and 14 belonged to conflicting groups. Shared sentences within a split and less literal relationships across examples can remain. The counts describe this filtered adversarial benchmark. [Checks and per-TSV hashes](split-audit.json)

For each model, development search maximized correctly merged paraphrases under a 1% or 5% false-merge budget. A third search maximized balanced accuracy. Ties prefer fewer false merges and then a higher threshold. The search uses scores rounded to millionths and accepts the entire tie at the threshold. These are operating-point selections, with no probability calibration claim.

## Source and terms

Google LLC released PAWS-Wiki Labeled (Final) with human judgments on English Wikipedia-derived sentence pairs generated using word swapping and back-translation. Attribution goes to Yuan Zhang, Jason Baldridge and Luheng He, NAACL 2019. The upstream dataset license allows use for any purpose and requests acknowledgement of Google as the data source. Its no-warranty terms are included with this study. No corpus sentences or trained models are shipped. [Paper](https://aclanthology.org/N19-1131/) · [Google release](https://github.com/google-research-datasets/paws/tree/02b29f3af1143620d1b7f352247e65c0bdd2ec18) · [Google license](https://github.com/google-research-datasets/paws/blob/02b29f3af1143620d1b7f352247e65c0bdd2ec18/LICENSE) · [Local terms](DATA-LICENSE.txt)

The original object returned HTTP 403 on December 1, 2026. The rebuild used a July 31, 2025 Internet Archive capture of the original Google object. Its 4,687,157 bytes hash to SHA-256 `1aad6cbb8a90b15563a0c154752c2b2c8e3bc5bdaa125172214d598bc76bc9fd`, matching the original release digest published by TensorFlow Datasets. The rebuild tries the Google object first and can reuse a verified tarball in scratch. [Original download](https://storage.googleapis.com/paws/english/paws_wiki_labeled_final.tar.gz) · [Original bytes in the archive](https://web.archive.org/web/20250731054122id_/https://storage.googleapis.com/paws/english/paws_wiki_labeled_final.tar.gz) · [Published checksum](https://github.com/tensorflow/datasets/blob/49ae139644e5200573298fb79df9938bb5f5665a/tensorflow_datasets/datasets/paws_wiki/checksums.tsv)

## Reproduce

From this directory, replay the two scored splits and verify the frozen report with Python's standard library. The 203 KiB compressed file holds only split-qualified IDs, labels, the prespecified slice flag and three integer scores per row.

```sh
python score.py --verify results.json
```

For a full rebuild, use CPython 3.12 and install the pinned dependencies in a scratch virtual environment. These commands download and checksum the source archive, fit on train, score dev/test and compare all scores, thresholds and counts against the stored result. Raw data and rebuilt outputs stay outside the checkout.

```sh
run_dir=/workspace/scratch/rumbo-transfer/paraphrase
python -m venv "$run_dir/venv"
"$run_dir/venv/bin/python" -m pip install -r requirements.txt
"$run_dir/venv/bin/python" -B rebuild.py --scratch "$run_dir" --out "$run_dir/rebuilt"
python score.py --scores "$run_dir/rebuilt/scores.tsv.gz" --verify results.json
cmp split-audit.json "$run_dir/rebuilt/split-audit.json"
```
