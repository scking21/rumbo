# Do clarifying questions improve search results after the user replies?

On **33 held-out ClariQ topics with 127 assessed facets**, the learned question selector reached **0.1688** mean document nDCG@3 with the observed answer. A generic-style selector reached **0.2074**, a BM25 question selector reached **0.1991**, and proceeding without a question reached **0.1494**. Higher is better. The preregistered learned-minus-generic difference was −0.0385 (95% topic bootstrap interval −0.0948 to +0.0172), with 7 topic gains, 16 losses and 10 ties. This experiment supplies no evidence that the learned ranker chose better questions than the generic-style alternative. [Registration](PROTOCOL.md) · [Official retrieval results](results/summary.json)

**Including the actual reply mattered more clearly than selecting the learned question.** The official retrieval score for that same question improved from 0.1096 without the answer to 0.1688 with it, a paired gain of +0.0593 (+0.0153 to +0.1063). Compared with the original request alone, the learned question plus answer gained +0.0194 (−0.0148 to +0.0585). The retrieval expansion from the question itself can lower ranking quality; adding the reply partly or fully reverses that loss on some topics. [Per-facet outcomes](results/facet-scores.json)

| Question policy and information available | Mean nDCG@3, equal topics | Mean nDCG@3, equal facets |
| --- | ---: | ---: |
| No question | 0.1494 | 0.1466 |
| Learned question alone | 0.1096 | 0.1084 |
| Learned question and observed reply | 0.1688 | 0.1672 |
| BM25-selected question alone | 0.1039 | 0.1003 |
| BM25-selected question and observed reply | 0.1991 | 0.1962 |
| Generic-style question alone | 0.1111 | 0.1116 |
| Generic-style question and observed reply | 0.2074 | 0.2031 |
| Learned selector asks only for a positive predicted gain | 0.1667 | 0.1650 |
| Hindsight best available question for each facet | 0.3845 | 0.3820 |

The stopping variant asked on 30 of 33 topics. The learned selector chose the same question as the generic policy on three matched topics and the same as BM25 on four. The generic policy chose the available question most similar to the most widely reused training question. That exact question appeared on only 3 of the 36 originally eligible shortlists. These are choices among questions with actual recorded replies for every target facet. The shortlist itself provides information that an unrestricted search agent would have to acquire. The hindsight row uses the target facet and its scores, which are hidden from all selectors. [Frozen choices](results/choices.json) · [Fit and availability counts](results/fit.json)

## What happened with an answer from the wrong facet?

The authors' official score table supplies a scalar for each facet and question with its own answer or with the answer omitted. Substituting a scalar from another facet would change the relevance judgments along with the reply. To hold those judgments fixed, the companion test ranked actual document IDs from the public Qulac topic indexes and used the ClariQ dev qrels. It was possible to match all 10,000 ClariQ candidate document IDs for each of eight topics covering 29 facets. The document ranker uses BM25, independently of the official precomputed retrieval model. The primary BM25 **question selector** above chooses a question; the supplementary BM25 **document ranker** below ranks documents. [Wrong-answer protocol and document scores](swap/README.md)

| Question policy | Independent document nDCG@3, genuine answer | Same question, other facet’s answer |
| --- | ---: | ---: |
| Learned | 0.0000 | 0.0000 |
| BM25 | 0.0178 | 0.0046 |
| Generic-style | 0.0332 | 0.0185 |

All 29 learned-selector top-three rankings changed when the answer was swapped. In each arm, only 3 of the 87 top-three slots had an explicit relevance judgment, and all three were nonpositive. The independent ranker scored 0.0463 from the original requests and 0.0319 from the learned questions alone. The eight topic pools covered 453 of 1,143 positive facet-document judgments, and two facets had no positively judged document anywhere in their 10,000-document pool. The matched official scores on these same eight topics were 0.1953 without a question and 0.2950 for the learned question with its answer. The zero swap contrast cannot establish indifference to the answer, or identify what the official retriever would do if given the wrong answer. [Actual ranked document IDs and donor facets](swap/evidence/rows.json) · [Judgment coverage](swap/evidence/qrels.json)

## Sampling, provenance and limitations

The study uses the official **development** split as held-out retrieval evaluation, with no tuning on those retrieval outcomes. All 61 topics from the earlier official-test clarification-need study have different IDs and normalized initial requests. Three of the 50 development topics were removed because their IDs appeared in an earlier Qulac study. Eleven of the remaining 47 had fewer than two facets with real replies. The 36 structurally eligible topics had 139 facets and at least two questions answered across all their facets. Of those, topics 174, 190 and 195 each lacked an official NDCG3 entry for one facet. The registered complete-topic rule excluded the entirety of those three topics, leaving 33 topics and 127 facets. The prior clarification-need study used the dev split to choose hyperparameters for a different target. [Earlier clarification-need study](../external/README.md) · [Eligibility code](corpus.py) · [Upstream split and collection](https://github.com/aliannejadi/ClariQ/blob/46885a544581a0af8aff0681d29e4971807e2912/README.md)

The ridge ranker used 1,797 topic/question rows from 136 labeled training topics. It received the original request and available question wording, with learned text features, BM25 and frozen MiniLM similarity. It never saw held-out answers, facet descriptions, clarification-need scores or document judgments to choose a question. The training and held-out folds share an upstream score file. The fitting accessor explicitly reads only the IDs on its training allowlist and verifies that the held-out facet IDs are disjoint. The 36 chosen question sets were sealed before opening the held-out score slice. [Selector implementation](select_questions.py) · [Frozen question choices](results/choices.json)

Crowd workers wrote replies while acting out an assigned facet. For 124 of the 127 measured learned-question replies, the supplied facet description contained content words absent from the initial request and question. In 57 of these replies at least half of those residual words appeared in the answer. This can favor answer-aware retrieval. The outcome is relevance of the top three documents to the assigned facet. It provides no direct measure of user satisfaction, question burden, or downstream board decisions. The bootstrap quantifies topic sampling variation conditional on this eligible frame. It omits fitting and annotation uncertainty; the secondary intervals have no multiplicity adjustment. [ClariQ paper, §§4–5](https://aclanthology.org/2021.emnlp-main.367/) · [Scoring and overlap definitions](score_outcomes.py)

The ClariQ release is pinned at 46885a544581a0af8aff0681d29e4971807e2912. Its tree and README do not specify a data license for redistribution of the combined TREC-derived text and crowd exchanges. The public study contains source identifiers, numerical outputs, digests and code. Source TSVs, released multifold score pickle and question bank are fetched into a private cache. The no-question condition is the released Q00001 action. We use the observed with_answer and no_answer entries for each selected question and preserve missingness. The official scorer’s minimum-score convention for an unobserved question is not a measured response. [Pinned data and scorer](https://github.com/aliannejadi/ClariQ/tree/46885a544581a0af8aff0681d29e4971807e2912) · [Upstream single-turn scoring rules](https://github.com/aliannejadi/ClariQ/blob/46885a544581a0af8aff0681d29e4971807e2912/src/clariq_eval_tool.py#L110-L160) · [Independent reranker provenance](swap/README.md)

## Replay

Use Python 3.12 in a checkout containing the earlier ClariQ and Qulac ID manifests. Run from this directory. The main experiment uses the companion model dependencies. The choices SHA-256 is 3fa3677e826c6c237d31b543b65c826f79a96400dc599c2725cbc083e35742ae. A fresh download and refit with a different Python hash seed reproduced every main result file byte for byte. Two unmodified functions from the pinned official evaluator reproduced all 635 with-answer/no-question scoring decisions for the five policies, and a separate check matched all 381 withheld-answer scores and all nine reported policy means. The wrong-answer supplement additionally replayed its eight document indexes and independently verified 348 retrieval metrics. [Official-function verification](verify_official.py) · [Supplement replay](swap/README.md)

```sh
python -m venv /tmp/clariq-outcome-env
/tmp/clariq-outcome-env/bin/pip install -r ../external/requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cache=/tmp/clariq-outcome-private
output=/tmp/clariq-outcome-replay
/tmp/clariq-outcome-env/bin/python select_questions.py --cache "$cache" --out "$output"
/tmp/clariq-outcome-env/bin/python score_outcomes.py --cache "$cache" --choices "$output/choices.json" --out "$output"
/tmp/clariq-outcome-env/bin/python verify_official.py --cache "$cache" --results "$output"
diff -qr results "$output"
```
