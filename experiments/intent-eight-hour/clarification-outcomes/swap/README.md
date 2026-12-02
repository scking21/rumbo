# Does the retrieved document change when the answer belongs to a different facet?

Swapping the observed answer to the learned selector’s question changed the top-three document set for **all 29 target facets**. Both the genuine and swapped answers scored **0.0000** on document nDCG@3. The relevance judgments covered only three of the 87 returned document positions in each arm, and none of those judged positions received positive gain. With all eight topics tied, the paired sign test has no informative pairs. The data establish sensitivity of the ranking to answer wording. They provide little evidence about which answer produced more relevant documents. [Per-facet rankings](evidence/rows.json) · [Metric audit](metric-audit.json)

| Question selector | Facets | Topics | Request only | Add question | Add genuine answer | Add swapped answer | Genuine − swapped | Topic wins / ties / losses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Learned | 29 | 8 | 0.0463 | 0.0319 | 0.0000 | 0.0000 | 0.0000 | 0 / 8 / 0 |
| BM25 | 29 | 8 | 0.0463 | 0.0319 | 0.0178 | 0.0046 | +0.0132 | 2 / 6 / 0 |
| Generic | 29 | 8 | 0.0463 | 0.0532 | 0.0332 | 0.0185 | +0.0147 | 1 / 7 / 0 |

Values average target facets within each topic, then weight each topic equally. BM25 and generic refer to ways to choose the clarifying question. All document rankings use the same independent BM25 model. Even with genuine answers, all three selectors fell below request-only retrieval on this subset. BM25’s apparent genuine-over-swapped advantage occurred on topics 118 and 164, and the generic selector’s advantage occurred on topic 118 alone. [Full contrasts and judgment coverage](evidence/summary.json)

## Population and coverage

The frozen parent choices covered 36 of the 50 official development topics. All 36 had a Qulac archive and at least one chosen question with differing observed answers. The prespecified hash order selected topics 79, 191, 164, 71, 123, 118, 45 and 83. Each of these archives contained all 10,000 official ClariQ document IDs for its topic. All 87 selected topic/facet/selector combinations had a genuine reply, an eligible donor reply and a positive ideal DCG. The 28 topics after the cap did not undergo pool comparison. Eleven of the 14 topics outside the parent frame lacked a numerically corresponding Qulac archive. [Selection decisions and pool hashes](evidence/sample.json)

The eight document pools contained 453 of 1,143 positive target-facet/document judgments, counted separately for each facet. Two facets had no positively judged document in the entire official top-10,000 pool. The ideal DCG used *all* judgments for each facet, including those outside the pool. The request-only top threes had 13 explicitly judged positions out of 87, compared with 3 for learned genuine, 5 for BM25 genuine and 8 for generic genuine. Unjudged positions received zero gain under the registered metric. [Facet judgment coverage and hashes](evidence/qrels.json)

## Reproduction

The reranker joins the pinned ClariQ single-turn development records and facet qrels to Qulac's released per-topic document term frequencies. For a swap it keeps the same original request, selected question, document pool and target judgments, and substitutes the observed answer from a different facet. Answer identifiers are one-based data-row numbers in the pinned development TSV. Each output includes document identifiers and BM25 scores for the actual top three. ClariQ’s official precomputed query-likelihood retrieval scores are analyzed separately in the parent study. [Protocol](SWAP-PROTOCOL.md) · [ClariQ release](https://github.com/aliannejadi/ClariQ/tree/46885a544581a0af8aff0681d29e4971807e2912) · [Qulac topic indexes](https://ciir.cs.umass.edu/downloads/qulac/data/topic_indexes/)

Run from this directory with Python 3.11 or newer and KrovetzStemmer 0.8 installed. The program checks the protocol and question-choice digests, verifies ClariQ files against pinned Git blob IDs and records SHA-256 digests for the Qulac archives. Downloads require about 232 MB. With Python 3.12 and GCC, this run built the pinned stemmer source package using `CC=gcc CXX=g++ LDSHARED='gcc -shared'`. [Source manifest](evidence/sources.json)

```sh
python -m pip install KrovetzStemmer==0.8
swap_cache=$(mktemp -d)
swap_out=$(mktemp -d)
python rerank.py --choices ../results/choices.json \
  --choices-sha256 3fa3677e826c6c237d31b543b65c826f79a96400dc599c2725cbc083e35742ae \
  --cache "$swap_cache" --out "$swap_out"
python verify_metrics.py --evidence "$swap_out" --qrels "$swap_cache/dev.qrel" > "$swap_out/metric-audit.json"
cmp metric-audit.json "$swap_out/metric-audit.json"
for report in rows summary qrels sample sources; do
  cmp "evidence/$report.json" "$swap_out/$report.json" || exit 1
done
```

A fresh-cache replay independently downloaded the source files and reproduced all five evidence files and the audit receipt byte for byte. An independent metric implementation recomputed the 348 registered document metrics and verified that each of the 87 swapped rankings and scores matched the donor’s own genuine retrieval for the same question. [Replay digests](replay.json) · [Independent verifier](verify_metrics.py)
