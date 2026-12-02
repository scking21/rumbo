# MASSIVE multilingual intent transfer

This local supplement to experiment #84 uses 24 English source utterances from the official Amazon MASSIVE 1.1 test partition and the corresponding Spanish and German localizations. Each of eight neighboring alarm, calendar and date/time intents contributes three source IDs. The task is to choose one of eight known intents. It measures routing alone. An intent label carries no evidence about correctly extracting arguments, asking for clarification, or actually carrying out a request.

The deterministic sampling plan was hash-committed before inspecting example predictions. The short packet IDs hide MASSIVE source IDs and registered labels. Each of the six model readers receives one 12-item packet with a single language, the same action descriptions and no examples. Two packets cover each locale. The reader sees neither a corresponding translation nor another reader's response. The first returns are preserved as submitted.

## Results

All six model readers returned one in-catalog answer for every utterance. Each locale column measures the same 24 source IDs. The final two columns measure agreement at the source level across all three languages.

| System | English correct | Spanish correct | German correct | Correct in all three | Same prediction in all three |
| --- | ---: | ---: | ---: | ---: | ---: |
| Six masked model-reader packets | 23/24 | 23/24 | 23/24 | 23/24 | 24/24 |
| English-trained lexical classifier | 19/24 | 13/24 | 6/24 | 2/24 | 2/24 |
| Locale-matched lexical classifiers | 19/24 | 19/24 | 18/24 | 16/24 | 19/24 |

The model readers assigned the same label in every language for every source. All three readers who saw source ID 50 chose `datetime_query` for a request to tell the time in GMT+5. MASSIVE assigns `datetime_convert`. This shared error exposes a boundary between asking for a time and converting to another zone. The model's consistent choice across languages was insufficient to match the official label.

Training the lexical classifier on the target locale raised Spanish accuracy from 13 to 19 and German from 6 to 18 on the 24 shared sources. Spanish gained 8 previously missed cases and lost 2 previously correct cases. German gained 16 and lost 4. The registered training set included 2,480 utterances per locale. Across the eight intents, all 601 English test rows had aligned localized intent labels, and 557 passed the train/dev normalized-text duplicate screen before the balanced sample was drawn.

## Inspect or reproduce

- `preregistration.json` records the seed, ordered action catalog, sampling, partition policy, reader and baseline metrics.
- `prepare.py` verifies the archive, verifies split counts, rejects test utterances with normalized equivalents anywhere in their locale's train or dev split, selects source IDs and writes six packets.
- `packets/` holds reader inputs. `selection_manifest.json` is the scoring key and source linkage. Keep it away from fresh readers.
- `FROZEN.sha256` binds the original plan, packet builder, scoring key and six packets.
- `returns/` holds six unedited JSON response files. `RETURNS.sha256` binds them. `reader_receipts.json` identifies the task path for each first return.
- `replay.py` verifies packet and return hashes, verifies original source file checksums, fits the English-trained and locale-trained lexical controls, and scores all three systems. `output/summary.json` contains totals and paired source-level results. Each system has a JSON ledger with every answer and official gold; errors are also listed in the summary.

The release archive is available without credentials. To restore its unmodified input files in this folder:

```sh
mkdir -p data
curl --fail --location --retry 3 --output data/amazon-massive-dataset-1.1.tar.gz https://amazon-massive-nlu-dataset.s3.amazonaws.com/amazon-massive-dataset-1.1.tar.gz
sha256sum data/amazon-massive-dataset-1.1.tar.gz
tar -xzf data/amazon-massive-dataset-1.1.tar.gz -C data 1.1/NOTICE.md 1.1/LICENSE 1.1/data/es-ES.jsonl 1.1/data/en-US.jsonl 1.1/data/de-DE.jsonl
python prepare.py
sha256sum -c FROZEN.sha256
python replay.py --verify-only
python replay.py
```

Expected archive SHA-256 is `4cba5faa11c71437928e17cb1b9b3d8b8e727e7ea363a3a9a8045e19c0491577`; the archive has 40,251,390 bytes. These scripts were run with Python 3.12.14, scikit-learn 1.8.0, NumPy 2.3.5 and SciPy 1.17.0. The packet builder uses only the Python standard library. The full replay includes every paired comparison and is local.

## Interpretation and attribution

The lexical models fit character n-gram TF-IDF and intent centroids using only official training utterances for the registered intents. The English-trained control uses its English vocabulary unchanged on Spanish and German. The locale-matched control uses training labels and vocabulary from that locale. Their English predictions coincide by construction. Pairing is by original English source ID. Three localizations of an ID form one cluster, including when a localizer changes entities or phrasing. Per-locale counts have denominators of 24, and all-three correctness has a denominator of 24 source IDs. This balanced subset deliberately gives rare intents the same weight as frequent ones.

Official test membership applies to the trained controls. MASSIVE has been public since 2022 and model readers may have encountered it during training. These first-return judgments come from AI readers. The eight-way closed catalog and three selected locales limit interpretation. MASSIVE is crowdsourced and the authors report possible noisy localized utterances, artificial phrasing and inconsistently preserved word spacing. [ACL paper](https://aclanthology.org/2023.acl-long.235/)

MASSIVE is copyright Amazon.com Inc. or its affiliates. The dataset is distributed under Creative Commons Attribution 4.0 International. The English source text comes from SLURP, also CC BY 4.0. This supplement selects and pairs a subset, changes its order, assigns opaque IDs, adds catalog descriptions and reports new predictions. The utterance text is reproduced as supplied. The original archive license and notice are preserved under `data/1.1/`. [Release and data dictionary](https://github.com/alexa/massive/blob/f966f21846043aabef9b0f974fa7970027f43738/README.md) · [Amazon notice](https://github.com/alexa/massive/blob/f966f21846043aabef9b0f974fa7970027f43738/NOTICE.md) · [License](https://creativecommons.org/licenses/by/4.0/) · [SLURP paper](https://aclanthology.org/2020.emnlp-main.588/)
