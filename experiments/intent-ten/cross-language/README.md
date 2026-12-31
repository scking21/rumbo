# When the request is in Spanish and the labeled examples are in English

Connecting Spanish requests to English examples through aligned translations raised macro recall from **33.19% to 60.94%** on nine MASSIVE 1.0 intents. The transfer method recovered 233 cases that direct matching missed and lost 59 that direct matching got right. Its largest error category was mistaking a request to set a calendar event for a question about the calendar, on 40 of 209 event-setting requests. [Design](PROTOCOL.md) · [Per-ID outcomes](predictions.tsv)

## What each method knew

MASSIVE supplies English assistant requests, their Spanish localizations, official train/test partitions and intent labels. We used every held-out test ID for querying, changing or removing alarms, calendar events and lists. There were **640 distinct test IDs**, 21–209 per intent. Both languages describe the same underlying request at each ID. We selected 2,048 aligned pairs from the full training partition by a deterministic hash and then sampled 32 labeled English examples from each of the nine intents from the remaining IDs. No ID crossed the memory, translation-pair or test boundaries. The development split was unused. [Dataset release](https://github.com/alexa/massive) · [Selection and classifier](run.py)

| Method | Test query | Evidence available to the classifier | Correct / 640 | Accuracy | Macro recall |
| --- | --- | --- | ---: | ---: | ---: |
| English reference | English | 288 labeled English examples | 350 | 54.69% | 63.82% |
| Direct | Spanish | Same labeled English examples | 176 | 27.50% | 33.19% |
| Aligned translations | Spanish | Same English examples plus 2,048 paired English/Spanish training utterances without intent labels | 350 | 54.69% | 60.94% |
| Scrambled translations | Spanish | Same examples and training utterances, with the bilingual alignment rotated | 56 | 8.75% | 10.04% |
| Spanish labeled control | Spanish | Spanish localizations of the 288 memory examples with their labels attached | 372 | 58.13% | 62.30% |

The direct and monolingual methods retrieved the five closest examples by binary TF-IDF cosine similarity over words and character trigrams. All vocabularies and inverse document frequencies came from the corresponding training index. The aligned method retrieved five Spanish members of the translation pairs. For each pair, its English member retrieved five labeled English examples. Similarity-weighted votes from those examples determined the predicted intent. The aligned method therefore had **translation supervision**. The Spanish labeled control had **intent supervision on Spanish text**. Every method returned a label on all 640 IDs.

## Which requests changed

The primary endpoint gives equal weight to recall for each intent. The aligned method's gain over direct matching was **27.76 percentage points**. A paired, intent-stratified bootstrap over test IDs gave a 95% interval of **21.90 to 33.40 points** using 2,000 resamples. Ten IDs repeated a normalized utterance from either language's fitted materials. Excluding all ten left a gain of **28.02 points** on 630 IDs. The interval describes variation in test IDs with the training pool held fixed. [Offline scorer](score.py)

| Official intent | Test IDs | Direct correct | Aligned correct | Spanish labeled correct |
| --- | ---: | ---: | ---: | ---: |
| alarm_query | 34 | 7 | 25 | 24 |
| alarm_remove | 21 | 8 | 12 | 13 |
| alarm_set | 41 | 7 | 34 | 34 |
| calendar_query | 126 | 14 | 62 | 52 |
| calendar_remove | 67 | 41 | 50 | 54 |
| calendar_set | 209 | 35 | 88 | 115 |
| lists_createoradd | 39 | 16 | 25 | 21 |
| lists_query | 51 | 15 | 27 | 29 |
| lists_remove | 52 | 33 | 27 | 30 |

- For “está mi alarma activada” (“is my alarm set”, ID 4851), direct matching predicted setting an alarm. The closest Spanish training phrase was “tengo alguna alarma activada” (pair 2872). Its English counterpart retrieved a majority for querying alarms, as did the next two pairs. The transfer method correctly predicted a query.
- For “podrías repetir este evento” (“could you repeat this event”, ID 7122), direct matching correctly predicted setting a calendar event. The closest Spanish phrase was “podrías borrar este evento” (“could you delete this event”, pair 8477). The transfer method predicted removal. A small change to the verb reverses the action.
- List removal lost six correct answers overall. For “eliminar todas las listas” (“delete all lists”, ID 10565), the three closest Spanish phrases concerned naming all lists, deleting appointments and deleting meetings. Their combined evidence with two other neighbors produced calendar removal. The direct and Spanish labeled methods both correctly selected list removal.

A retrospective check used the official intent of the closest translation pair after predictions were fixed. The aligned method was correct on 283/409 requests whose nearest pair shared the intent, 44/147 whose nearest pair had another one of the nine intents, and 23/84 whose nearest pair came from elsewhere in MASSIVE. This helps distinguish failures to retrieve a relevant translation pair from errors that persist even with one. [Per-ID outcomes, including closest pair](predictions.tsv)

## What this measures

In this small Spanish-to-English retrieval task, bilingual alignment supplied information that shared spellings alone often missed. It still yielded the wrong label on 290/640 requests. The sample covers one language pair, one deterministic memory draw and nine closed-set labels. Localized requests and different IDs can share wording. The small English memory itself recognized only 350/640 English requests. Strong multilingual encoders, free-form live handoffs, entity extraction and actual permissions were outside the experiment. Rumbo's earlier MultiWOZ study concerned constraint retention in English dialogue. This experiment changes the language of an intent-classification query. [Earlier study](../../intent-recovery-5/README.md)

## Replay

The scorer uses Python 3.9+ and the standard library. From this directory, replay the metrics offline from the checked-in per-ID predictions. The TSV contains IDs, labels, flags and predictions. It omits utterances and worker metadata.

```sh
python3 score.py
```

To regenerate the classifier results against the original data, download the official 1.0 tarball once or supply an existing copy. The command checks the release and both language members by SHA-256, rebuilds the row set and predictions, and compares them with the TSV. It took under 15 seconds on the study machine.

```sh
curl -fL https://amazon-massive-nlu-dataset.s3.amazonaws.com/amazon-massive-dataset-1.0.tar.gz -o /tmp/rumbo-massive-1.0.tar.gz
python3 run.py /tmp/rumbo-massive-1.0.tar.gz
```

## Attribution and source integrity

MASSIVE 1.0, © Amazon.com Inc. or its affiliates, was created by localizing SLURP English text. Credit for MASSIVE goes to FitzGerald et al. (2022), and for SLURP to Bastianelli, Vanzo, Swietojanski and Rieser (2020). The original utterances, sample quotations and source-derived annotations are available under CC BY 4.0. This study selected rows, added predictions and diagnostic flags, and reports short excerpts with English glosses. The upstream archive contains its LICENSE, NOTICE.md and CITATION.md. [MASSIVE paper](https://arxiv.org/abs/2204.08582) · [SLURP paper](https://aclanthology.org/2020.emnlp-main.588/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [Original release](https://amazon-massive-nlu-dataset.s3.amazonaws.com/amazon-massive-dataset-1.0.tar.gz)

| Source | SHA-256 |
| --- | --- |
| MASSIVE 1.0 tar.gz | `7df623fd2d300a4d235d6ee5bd396c9a28258d3a0ccb29abdb054506eba153f8` |
| 1.0/data/en-US.jsonl | `c70f75c6a543a26e249ec383df67733ad9b1066f6c0406c2e04a3f03356e407e` |
| 1.0/data/es-ES.jsonl | `310462a79fa181ff83c643a8d356c7b8155fd37a25e80a77ba3ca9b29305c4a5` |
