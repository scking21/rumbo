# Does the quote contain an answer to this question?

A pretrained question-answering model recognized 12 of 24 unsupported requests on Rumbo’s previously examined 48-question bank. It also withheld three of the 24 supported answers. The frozen lookup warning on the same bank recognized zero unsupported requests and raised zero false alarms. The model made 33/48 correct support decisions and the warning made 24/48. The experiment measures when to answer. Extracting a plausible word can still give a wrong answer. [Registered design](PROTOCOL.md) · [Prediction margins and source span offsets](evidence/predictions.json) · [Shipped and candidate CLI observations](../lookup-evaluation/README.md)

| Evaluation at the registered zero margin | Unsupported questions correctly sent for verification | Supported answers retained | Correct decisions |
|---|---:|---:|---:|
| Frozen lookup warning, previously examined Rumbo bank | 0/24 | 24/24 | 24/48 |
| Extractive model, same Rumbo bank | 12/24 | 21/24 | 33/48 |
| Extractive model, sampled SQuAD2 development paragraphs | 170/192 | 166/192 | 336/384 |

On the invitation question, the quote said the **envelope** was ivory. The request asked about the **paper inside**. The model proposed “ivory” with a margin of +8.81 over its no-answer score. On a different item, it correctly requested verification about which shop the user chose after the quote only ruled out the station kiosk. At the other extreme, it requested verification about whether a camera would add a date stamp even though the user had explicitly switched it off. [Source questions and quotes](../lookup-evaluation/data/public/tasks.jsonl) · [Case labels](../lookup-evaluation/data/secret/key.jsonl)

The threshold matters. At −5 the model recognized 8/24 unsupported requests and kept all 24 supported answers. At +5 it recognized 18/24 and kept 18/24. All three thresholds were specified before inference. The original 48-case outcomes were already public when the model was selected. The SQuAD2 control used 384 distinct paragraphs in the same domain on which the model was trained. Neither sample establishes the field error rate. [All thresholds and question forms](evidence/summary.json) · [Independent-bank design](TRANSFER.md)

The fixed model is the Optimum ONNX export of deepset's English RoBERTa SQuAD2 reader. It selects a span up to 30 context tokens long or abstains using the classifier token's score. It receives the question and quote alone. Nothing calls this model from the shipped product. The stored 496 MB model and original benchmark download stay outside the repository. [Pinned model and license](https://huggingface.co/optimum/roberta-base-squad2/tree/db07770d7fa024df076e60947b445b0b3290f8eb) · [SQuAD2 dataset and paper](https://rajpurkar.github.io/SQuAD-explorer/) · [Exact inputs](inputs.json)

The first run used two CPU inference threads. The inference calls on the 48 short Rumbo quotes took 3.08 seconds elapsed in total; 384 longer SQuAD2 inputs took 77.76 seconds. Initialization took a further 3.01 seconds. The elapsed values exclude the initial download, tokenization, result analysis and repository work. [Measured times](evidence/timings.json)

In a subsequent prospective trial, an independent author wrote 16 new paired situations after the model and threshold were frozen. The model recovered 10/16 missing-support cases and retained 14/16 supported answers. The lookup warning recovered 1/16 and retained 15/16. One grant-of-permission case drew a genuine interpretation disagreement. The net improvement persisted when that case was removed or given the alternative label. [Independent transfer and label sensitivity](transfer/README.md)

## Replay

From this directory, install the sibling external study's pinned dependencies in a Python 3.12 environment. Run the following with new cache and output directories. Rescoring uses the distributed, non-text prediction rows.

```sh
python -m pip install -r ../external/requirements.txt
python -B fetch.py --cache /tmp/rumbo-answerability-inputs
python -B evaluate.py run --cache /tmp/rumbo-answerability-inputs --out /tmp/rumbo-answerability-replay
python -B evaluate.py rescore --out evidence
```

Compare the replay's `summary.json` and `eligibility.json` with the saved versions. Scores can differ slightly across hardware or runtime providers; elapsed time varies between executions.
