# Predicting when search requests need clarification

On ClariQ’s 61 held-out search topics, adding sentence embeddings to a lexical classifier changed mean ordinal forecast error from **0.13927 to 0.13712**. Lower is better. The paired difference was −0.00215, with a 95% topic bootstrap interval from −0.01005 to +0.00583. These data leave the direction of the gain uncertain. At the registered decision threshold, the combined predictor missed 8 of 22 high-need requests and asked about 15 of 39 lower-need requests. An independent blinded model reader asked fewer questions and missed more high-need requests. [Protocol](PROTOCOL.md) · [Scores](results/scores.json)

| Predictor | Ranked probability score ↓ | Exact rating / 61 | Ordinal MAE ↓ | Weighted F1 | Asked | Asked on lower-need / 39 | Missed high-need / 22 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Training prevalence | 0.14215 | 31 | 0.557 | 0.342 | 0 | 0 | 22 |
| Word and character features | 0.13927 | 32 | 0.623 | 0.504 | 26 | 14 | 10 |
| Frozen sentence embeddings | 0.13816 | 28 | 0.623 | 0.413 | 25 | 14 | 11 |
| Combined features | 0.13712 | 29 | 0.639 | 0.443 | 29 | 15 | 8 |
| One blinded model reader | 0.14391 | 31 | 0.541 | 0.507 | 15 | 7 | 14 |

Always asking would flag all 39 lower-need items. Always proceeding would miss all 22 high-need items. A lower-need item can still benefit from a question. Here “high need” means a human rating of 3 or 4, and “ask” means the model gave those two ratings at least 50% combined probability. Tightening the target to level 4 left only four positive cases. All three supervised text predictors missed all four using the analogous probability rule, and the reader missed two. [Derived counts and confusion matrices](results/scores.json)

## What was measured

Aliannejadi et al. collected human conversational formulations of search requests. Two annotators rated the need for clarification on a 1–4 scale. A third decided disagreements. The paper reports Cohen’s κ of 0.78 for this annotation task. The authors describe the test topics as newly collected. Training partly extends Qulac, which was used in earlier Rumbo work. Only each topic's initial wording entered prediction. The 4,499 annotated facet/question rows in the answer file contribute 61 topic-level observations. Topic 260 contains two phrasings with the same label, and the predictor saw its official released test wording. [Dataset and split](https://github.com/aliannejadi/ClariQ/blob/46885a544581a0af8aff0681d29e4971807e2912/README.md) · [Paper, §4.1](https://aclanthology.org/2021.emnlp-main.367/) · [Input exception](DATA-NOTE.md)

All 187 training and 50 development topics contributed to the final fit, with zero normalized exact request overlap across splits. Combined training/development support for levels 1–4 was 29, 95, 78 and 35. Test support was 8, 31, 18 and 4. Each model selected C=1 on held-out development forecasts. Ranked probability score averages the squared error across the three cumulative thresholds, so it rewards placing probability near the observed label. The challenge's weighted F1 evaluates the single selected class. The lexical model got more exact ratings despite higher ordinal forecast error. For context, the authors reported 0.6070 test F1 for their RoBERTa classifier in Table 4, above every reader and classifier tested here. They did not report the ranked probability score or these binary decision costs for that classifier. [Development grid and digests](results/fit.json) · [Upstream evaluator](https://github.com/aliannejadi/ClariQ/blob/46885a544581a0af8aff0681d29e4971807e2912/src/clariq_eval_tool.py#L12-L33)

Nine test requests began with a two-word opening unseen in train/development. The combined-minus-lexical difference was −0.01594 on those nine (95% paired interval −0.02338 to −0.00801) and +0.00024 on the other 52 (−0.00879 to +0.00947). This diagnostic subdivides a small public test split using a shallow measure of wording variation. The bootstrap treats topics as exchangeable and conditions on the fitted models. It omits model-training and annotation uncertainty. The fresh model rated all 61 in one context with original requests in opaque-ID order. The forecasts are correlated through that reader and prior training exposure is unknown. [Frozen reader instructions](READER.md) · [Actual first return](results/first-response.json) · [Source-ID mapping and probabilities](results/reader.json)

ClariQ measures an annotator’s assessment at the start of open-domain search. A board assistant has access to artifacts, may already know the missing fact, and can incur different costs when guessing or asking. This study supplies no observed Rumbo requester outcomes or evidence that one policy should ship. The related multi-turn [CANARD study](canard/README.md) tests what conversation history contributes to interpreting a later question. [Research implications from OpenAI, Google and Anthropic](RESEARCH.md)

## Provenance and replay

The four ClariQ inputs come from commit 46885a544581a0af8aff0681d29e4971807e2912. The repository tree and deposit README do not identify a license covering redistribution of its conversation text. This directory distributes only code, IDs, derived scores, forecasts and hashes. Reconstruction fetches the TSVs from the authors into the private cache you specify. The frozen MiniLM model is Apache-2.0 at revision 1110a243fdf4706b3f48f1d95db1a4f5529b4d41. The loader verifies the four upstream Git blobs, ONNX weights and tokenizer. [ClariQ pinned tree](https://github.com/aliannejadi/ClariQ/tree/46885a544581a0af8aff0681d29e4971807e2912) · [Model card and license](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) · [Download locations and digests](sources.py)

Run in this directory with Python 3.12. The evaluation was run with CPU ONNX Runtime and single-threaded BLAS. A second download with a different Python hash seed reproduced the predictions, fit summary and final scores byte for byte. Floating-point results on other hardware can vary. An independent standard-library implementation checked the ordinal metrics, confusion matrices, weighted F1 and high-need decisions directly from the official TSV. The first model response is a captured experimental observation, so its exact return is provided for replay.

```sh
python -m venv /tmp/clariq-env
/tmp/clariq-env/bin/pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cache=/tmp/clariq-private
output=/tmp/clariq-replay
/tmp/clariq-env/bin/python predict.py --cache "$cache" --out "$output"
/tmp/clariq-env/bin/python reader_packet.py --cache "$cache" --answers results/first-response.json --out "$output/reader.json"
/tmp/clariq-env/bin/python score.py --cache "$cache" --forecasts "$output/predictions.json" --reader "$output/reader.json" --out "$output"
/tmp/clariq-env/bin/python verify.py --cache "$cache" --results "$output"
cmp results/scores.json "$output/scores.json"
```

The initial protocol, supervised forecast file and first reader return were frozen in that order before test scoring. The supervised prediction SHA-256 was 8140bcb0ed814de7ca08e408a17253a1625c0fc1db7bd1da4780616eb0660105 and the original reader return SHA-256 was b95dc019de94a4cbef550cc8dae13bb2b5a1d8842a023f2d8c62517f9be75dfb. [Frozen estimates](results/predictions.json) · [Protocol](PROTOCOL.md) · [First scoring exception and resolution](DATA-NOTE.md)
