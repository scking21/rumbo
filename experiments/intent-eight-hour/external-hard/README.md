# CANARD source attribution with the article held constant

**The registered primary comparison had zero eligible pairs.** After excluding every conversation used in the earlier cross-article experiment, the official test split contained 1,171 possible cross-conversation turn pairs sharing an article and sufficient prior history. None repeated the same normalized question. The earlier finding that context helped identify a rewrite across articles therefore has no direct replication on fresh conversations under these stricter conditions. [Frozen registration on the research branch](https://github.com/scking21/rumbo/blob/4aab0ec5c8fc27497d93d3f0f79a60ba99838bb7/experiments/intent-eight-hour/external-hard/PROTOCOL.md) · [Independent eligibility audit](audit.json)

The two prespecified secondary frames supplied only seven pairs. When the identical question recurred in a single conversation, the semantic matcher chose the correct source rewrite in **3 of 6** decisions with all genuine history, 3 of 6 with earlier answers, and 4 of 6 with the latest exchange. On similar questions from different conversations, it got **7 of 8** with full history and **8 of 8 from the current wording alone**. Neither result establishes that the reader needed the earlier user turns. [Models and pair outcomes](results/summary.json)

## From 771 conversations to seven pairs

The official 5,571-turn CANARD test split has 771 distinct QuAC dialogues. Removing all 392 previously evaluated dialogue IDs removed 2,987 turns. The remaining 379 dialogues had 2,584 turns across 342 article titles. Requiring at least one prior question/answer exchange and nonempty questions and human rewrites left 2,205 turns. Only 37 titles had multiple remaining dialogues. All selected pairs shared the exact article-title string as well as its normalized representation. [Original UMD deposit](https://doi.org/10.13016/zcop-ns5d) · [Previously used conversation IDs](../external/canard/results/cases.json) · [Frame counts](results/frame.json)

| Registered frame in selection order | Eligible edges before prior-frame exclusions | Eligible dialogues | Edges after exclusions | Selected pairs | Decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Same article, exact question, different dialogues | 0 | 0 | 0 | 0 | 0 |
| Same article, exact question repeated within a dialogue | 6 | 3 | 6 | 3 | 6 |
| Same article, similar questions, different dialogues | 4 | 8 | 4 | 4 | 8 |

The within-dialogue search compared 6,119 turn pairs. Six pairs shared the same wording and had distinct rewrites, and hash ordering selected one pair in each of three dialogues. The relaxed frame required both a word-set Jaccard score of at least 0.50 and a character-sequence ratio of at least 0.60. All four qualifying pairs used different sections within the same article. Section text was withheld in the main comparisons. Eleven distinct dialogues contributed to the two secondary frames. [Sampling and scorer](study.py) · [Protocol](PROTOCOL.md)

## What matched the source

Each pair contributed one decision for each original source turn. Both decisions had the same two human rewrite options in the same order. With the same exact wording on both sides, an article-only or current-question-only matcher necessarily gets one of two correct. For the relaxed pairs the two current questions can already distinguish their sources.

| Source available | Exact repetition, semantic / 6 | Exact repetition, lexical / 6 | Similar questions, semantic / 8 | Similar questions, lexical / 8 |
| --- | ---: | ---: | ---: | ---: |
| Article only | 3 | 3 | 4 | 4 |
| Current wording only | 3 | 3 | 8 | 8 |
| Current wording and article | 3 | 3 | 7 | 7 |
| Add latest exchange | 4 | 4 | 8 | 8 |
| Add earlier user questions | 3 | 3 | 7 | 8 |
| Add earlier answers | 3 | 4 | 7 | 7 |
| Add both genuine roles | 3 | 4 | 7 | 8 |
| Add both genuine roles and section | 3 | 4 | 8 | 8 |
| Substitute the competing source's earlier turns | 3 | 2 | 4 | 7 |

Semantic full history and the earlier-answer baseline made the same success/failure decisions throughout both small secondary frames. The lexical matcher gained one relaxed decision over earlier answers. These outcomes concern three and four pairs respectively. A bootstrap interval of zero width where every observed paired difference was zero describes this sample only. In a within-dialogue swap, the earlier target receives history from later in that same conversation, which can include information revealed subsequently. In the relaxed frame the swapped history actively favors the competing rewrite. [Semantic choices and margins](results/semantic-cases.json) · [Lexical choices and margins](results/lexical-cases.json)

The recorded gold is the alignment between a human rewrite and the source turn it was written for. A different rewrite can also make sense in context. CANARD supplies no independent answer-equivalence judgment for these paired options. This experiment measures forced-choice source attribution and leaves unique answer correctness unmeasured. [CANARD paper](https://aclanthology.org/D19-1605/) · [QuAC paper](https://aclanthology.org/D18-1241/)

## Provenance and replay

The authors' CANARD archive is explicitly licensed under CC BY-SA 4.0 in its bundled readme. The published artifacts contain IDs, hashes, eligibility counts, choices and score margins. The source archive and text remain in the private cache provided at replay. Both frozen matchers use the companion study's implementation. TF-IDF fitting excluded every test article. The Apache-2.0 sentence encoder used revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. [Original archive](https://drum.lib.umd.edu/bitstreams/7bce2c7e-9df3-4134-a5cc-78d0784c5f45/download) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [Model revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) · [Shared model requirements](../external/requirements.txt)

From this directory in a checkout containing the companion study, use Python 3.12. An independent verifier enumerates conversation pairs before turn pairs, checks the eligibility counts and selection, recomputes the case choices from score margins, and checks pair-level aggregates. A clean source download and run under a different Python hash seed reproduced the four result files byte for byte.

```sh
python -m venv /tmp/canard-hard-env
/tmp/canard-hard-env/bin/pip install -r ../external/requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cache=/tmp/canard-hard-private
output=/tmp/canard-hard-replay
/tmp/canard-hard-env/bin/python study.py --cache "$cache" --out "$output"
/tmp/canard-hard-env/bin/python verify.py --cache "$cache" --results "$output" --out "$output/../canard-hard-audit.json"
diff -qr results "$output"
cmp audit.json "$output/../canard-hard-audit.json"
```
