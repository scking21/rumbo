# Identifying a question’s referent from earlier dialogue

In **392 held-out conversations**, the same normalized question was asked in two different dialogues and had two different human-written standalone rewrites. A lexical matcher identified its source on 320 cases from the question and article/section titles, 357 with the latest exchange, and **381 with the full history**. The primary difference was +15.56 percentage points (95% paired bootstrap interval +12.24 to +18.88). The same comparison with frozen sentence embeddings was **363 to 383**, a smaller gain of +5.10 points (+3.06 to +7.40). Both outcomes show that earlier conversation can identify the intended rewrite. The strong metadata baseline accounts for much of the performance. [Preregistered lexical comparison](PROTOCOL.md) · [Semantic sensitivity specification](SEMANTIC-CHECK.md) · [Lexical results](results/summary.json) · [Semantic results](results/semantic-summary.json)

| Evidence supplied | Lexical correct / 392 | Semantic correct / 392 |
| --- | ---: | ---: |
| Current question alone | 196 | 196 |
| Current question, article title and section title | 320 | 363 |
| Add latest exchange to question and titles | 357 | 376 |
| Add all previous user questions | 350 | 368 |
| Add all previous answers | 371 | 383 |
| Add both genuine roles | 381 | 383 |
| Substitute the other candidate’s user questions, retain genuine answers | 328 | 367 |
| Substitute the other candidate’s questions and answers | 157 | 190 |
| Substitute an unrelated dialogue’s questions and answers | 319 | 354 |
| Both genuine roles, titles withheld | 353 | 357 |

The primary lexical comparison gained 61 cases and lost zero against title and section. The semantic comparison gained 20 and lost zero. Adding user questions to an answer-and-title baseline contributed ten additional successes with lexical matching. With sentence embeddings it gained two and lost two. In QuAC, answers quote article text, so both the title and an earlier answer can name the referent directly. The results support preserving distinctions among sources. They give limited evidence about how often agreement came uniquely from the user. [Per-case lexical margins](results/cases.json) · [Per-case semantic margins](results/semantic-cases.json)

## When does earlier user wording matter?

For 51 of 392 targets, a human standalone rewrite included a content word found in earlier user questions and absent from the current question, article and section titles, and every earlier answer. In these cases lexical matching got 40/51 correct with titles, 45 with titles and earlier answers, 48 with titles and earlier user questions, and 49 with all history. Swapping the other candidate’s user questions into otherwise genuine context reduced it to 38. The semantic title-and-section baseline already got 50/51, and full history got 51. These indicators capture shared words. They do not supply human judgments about which antecedent or utterance was indispensable. [Stratum rules](PROTOCOL.md) · [Counts for all four strata](results/summary.json)

The matched opposite history deliberately supplies evidence for the competing rewrite. To estimate the effect of unrelated noise, a later check substituted an entirely different conversation that shared neither candidate’s article title. Of 392 substitutions, 391 matched the target history length exactly. With only unrelated prior questions substituted, lexical accuracy was 369/392 and semantic accuracy was 381/392. With both roles substituted these fell to 319 and 354. The matched opposite histories in the table were more damaging than these third-party histories. [Post-result sensitivity plan](SENSITIVITY.md) · [Sensitivity outcomes](results/sensitivity.json)

## Corpus, sampling and interpretation

Elgohary, Peskov and Boyd-Graber commissioned stand-alone rewrites for questions in QuAC. QuAC paired a human questioner with an answerer who could see the source article. CANARD rewriters saw article and section titles, the previous exchanges and the current question. They wrote the rewrite before the current answer appeared. The CANARD archive contains 5,571 test records across 771 conversations. The study selected turns with at least one preceding question/answer and paired identical normalized current questions across distinct articles with distinct human rewrites. Hash-priority matching reduced 30,907 eligible edges involving 450 conversations to 196 disjoint pairs. No conversation was used twice. A perfectly deterministic method with only the common normalized question gets one side of each pair correct by design. Lexical IDF fitting used 4,067 original training dialogues after excluding every test article. [CANARD paper, §§2–3](https://aclanthology.org/D19-1605/) · [QuAC paper](https://aclanthology.org/D18-1241/) · [Implementation details](IMPLEMENTATION.md)

One normalized question accounted for 236 of the 392 targets. With that wording removed, the lexical comparison was 130/156 with titles and 151/156 with full history. The semantic comparison was 147/156 and 152/156. Giving each of the 59 normalized question formulations equal weight yielded +12.72 points for lexical matching (formulation bootstrap interval +7.91 to +18.08) and +3.22 points for semantic matching (+0.67 to +6.32). This weighting and third-party donor control were specified after seeing the primary results. The original pair bootstrap conditions on the matched frame and assumes independence across different pairs. Repeated formulations and 344 article titles limit population generalization. [Concentration and donor checks](results/sensitivity.json)

The benchmark asks a reader to pick between two independently written source rewrites on different articles. The options themselves identify many topics. An alternative can also be a reasonable interpretation of underspecified wording. Success here measures source identification in this selected frame. It does not establish the ability to generate a faithful unrestricted summary, ask a useful question, infer a private preference, distinguish a proposal from authorization, or improve decisions on a Rumbo board.

## Data rights and replay

The original archive is deposited by the authors at the University of Maryland. Its bundled readme explicitly licenses CANARD under CC BY-SA 4.0. SHA-256 is ec5fa4c580b5b3759401d691d6035fdc5caf5c481d4a735410e86b8664288110. This bundle publishes source identifiers, hashes, feature-overlap flags and derived scores. The code downloads the authors’ original archive into a caller-supplied cache. The companion semantic encoder uses the pinned Apache-2.0 MiniLM model. [UMD permanent deposit](https://doi.org/10.13016/zcop-ns5d) · [Original archive, including readme](https://drum.lib.umd.edu/bitstreams/7bce2c7e-9df3-4134-a5cc-78d0784c5f45/download) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [Pinned model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41)

Use the companion requirements with Python 3.12. Run these commands from this directory. The independent verifier re-derived each primary TF-IDF vector from document frequencies, checked all 3,920 score margins and choices against the selected dialogues, and checked aggregate counts for both encoders. A second archive download and model run reproduced all seven result files byte for byte on this CPU, including the unrelated-donor and formulation checks. The data and model cache are external to the repository.

```sh
python -m venv /tmp/canard-env
/tmp/canard-env/bin/pip install -r ../requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cache=/tmp/canard-private
output=/tmp/canard-replay
/tmp/canard-env/bin/python evaluate.py --cache "$cache" --out "$output"
/tmp/canard-env/bin/python semantic.py --cache "$cache" --out "$output"
/tmp/canard-env/bin/python sensitivity.py --cache "$cache" --results "$output"
/tmp/canard-env/bin/python verify.py --cache "$cache" --results "$output"
diff -qr results "$output"
```
