# Recovering an assigned search facet from a crowd-authored clarification reply

When four fresh native model readers saw a search query and the system's clarifying question, their forced choices matched the assigned facet on **5 of 32** targets. Showing the original crowd-authored reply raised recovery to **20 of 32**. Each question was shared by two different assigned facets with different actual replies. Averaging their paired differences within topic gives a **46.9 percentage-point gain across 16 topics**. Ten topics improved, six tied, and zero declined.

The experiment uses Qulac, a SIGIR 2019 benchmark built on TREC Web Track topics and facets. Workers answered while role-playing an assigned information need. These labels measure recovery of that assignment. Open-world intent, organic human preferences, user satisfaction, and a product's handling of saved context require separate evidence. [Original paper](https://doi.org/10.1145/3331184.3331265) · [Pinned source](https://github.com/aliannejadi/qulac/tree/89d156280b75b2107bec9d719bfcbab76e54ce96)

## Matched results

| Forced-choice method | Reply withheld | Reply retained | Mean paired topic change | Topics improved / tied / declined |
| --- | ---: | ---: | ---: | ---: |
| Primary native panel | 5/32 (15.6%) | 20/32 (62.5%) | +46.9 pp | 10 / 6 / 0 |
| Lexical TF–IDF cosine | 5/32 (15.6%) | 16/32 (50.0%) | +34.4 pp | 8 / 8 / 0 |
| Fresh native panel with reversed option order¹ | 5/32 (15.6%) | 20/32 (62.5%) | +46.9 pp | 10 / 6 / 0 |

¹ Sensitivity analysis registered after the primary results. It uses the same 16 topics. Neither the second panel nor the additional assignments increase the number of distinct topics.

In the primary native panel, 15 target rows changed from a wrong forced guess to the assigned facet and none changed in the opposite direction. Five were correct both times and 12 were wrong both times. The lexical model gained 11 and lost zero. It uses candidate-local smoothed TF–IDF, weights the reply twice and the query and question once each, and chooses the first option in a tie. These results show that ordinary word overlap explains part of the recovery benefit. The two approaches improved by different amounts on this selected sample.

Sampling deliberately included four topics with a reply shared across assigned facets. Forced accuracy on those topics rose from 2/8 to 3/8. Among the other twelve topics it rose from 3/24 to 17/24. One of the latter also had an exact collision. The gain depends on which replies are represented.

## Guessing versus warrant

Readers made a forced guess on every record and separately indicated whether one facet was warranted by the visible exchange.

| Native commitment outcome | Reply withheld | Reply retained |
| --- | ---: | ---: |
| Committed to the assigned facet | 0 | 18 |
| Committed to a different facet | 0 | 1 |
| Abstained | 32 | 13 |

Five retained replies had exactly the same normalized text for at least two candidate facets of that very question. Readers abstained on all five. In one case, the same reply was associated with four distinct facets. Eight more retained replies had multiple plausible readings in the pre-reader assessment. The reader also abstained on all eight. Of the 13 retained abstentions, two forced guesses happened to reach the assigned label. Abstention and forced-choice recovery answer different questions.

The before-reader assessor was one native model analyst. It inspected all 32 retained records in opaque order, including the two per topic, without the upstream assignment, collision flag or reader predictions. A conservative scoring rule additionally requires abstention on exact collisions. Primary decisions matched this assessment on 32/32 retained observations. A shared model family and the availability of both retained examples per topic to the assessor limit the independence of that agreement. The missing-evidence and exact-collision results are mechanically checkable.

## Where the reply helped and where it failed

- **An unrecoverable distinction in the wording.** On `58-5-12`, a reader chose the general photographic interpretation of a request for penguin imagery. The assigned facet concerned characters from an animated film. The reply omitted that distinction. The before-reader assessor and both reader panels favored the general option. A specific commitment can be reasonable on the visible wording while still missing the assigned label.
- **A collision that a forced score can reward.** On `69-4-2`, the same expression of uncertainty was supplied for a second facet, `69-5-2`. The primary and repeat readers' forced choices happened to hit the first assigned facet. Both abstained when asked whether the evidence licensed a unique choice.
- **Feedback on the wrong dimension.** For `44-2-9` and `44-4-9`, replies addressed the map's geographic scope. The candidate needs varied in presentation and intended use. Both retained readers abstained. The lexical rule reached one of the two assignments.
- **Where lexical matching failed.** In `59-2-3`, the reply specified the fence type. The readers recovered it. The candidate separated two parts of the material's name with punctuation while the reply joined them in one token. Under the frozen lexical rule another construction facet ranked first. For `29-3-7`, the reader related a request for up-to-date console games to the release-announcement facet, while the lexical rule kept its original wrong choice.

A post hoc label swap compares each retained prediction with the other selected target for its own query and question. Native hits fall from 20/32 under actual pairings to 4/32 under swapped labels. The lexical scores are 16/32 and 4/32. Withheld accuracy is 5/32 in both alignments for both methods. The two retained native guesses differed on 12/16 topics and recovered both assigned targets on seven. This is a descriptive check of reply specificity, using the same predictions.

## Sample and reading procedure

The analyst selected an ordinary-topic frame of 73 query titles before inspecting candidate replies for sampling. Structural requirements left 69 topics eligible, of which 35 allowed an exact-collision case. Salted SHA-256 orders select four collision topics, then twelve from the remaining eligible topics. The same procedure selects a question and two different observed answers per topic. Every option corresponds to an upstream facet for the topic. Two topics had three choices, six had four, seven had five and one had six. The frozen registration lists the filters and the source material inspected before registration. [Design](REGISTER.md) · [Exact loader and comparator](study.py) · [Sample counts](frame-counts.json) · [Source IDs](cases.json)

Each target appears once with its answer and once with the reply field omitted. Query, question, options, and option order match for that pair. Each fresh reader saw each topic once, eight with replies and eight without. Four roles rotate through four reader seats in four-topic blocks. Opaque record IDs replace source IDs in packets. Each reader worked in a new native-agent context with instructions to use only its assigned packet and emit codes. Tools used to read and save local packets were available. Blinding was procedural. The same backend may have served all readers and prior training exposure to Qulac is unknown. [Reader instructions](READER.txt) · [Pre-reader freeze](registration.json) · [First-response hashes](first-freeze.json)

The second native panel reversed candidate order, reassigned letters, changed record IDs and reordered packets. It preserved source text and the seat balance, and used four new contexts. After mapping back to original options, 30/32 retained and 31/32 withheld forced choices matched the primary reader. All three changes were between wrong options. They occurred on retained `44-4-9` and on both conditions of `29-5-7`. All 64 warranted decisions agreed, including the single retained commitment that missed gold. Reader variation and order changes are bundled in this check. [Follow-up protocol](REPEAT.md) · [Frozen permutation](repeat-registration.json) · [Panel results](repeat-summary.json)

The selected cases and repeated model seats support descriptive within-topic comparisons. The 32 targets share 16 questions and each reader judged multiple topics. The frame is purposive, the collision group enriched, the candidate set is supplied and responses are single-turn. Some replies practically restate a facet. Estimating question selection, learning personal preferences, retrieving stored context and downstream task success each require separate outcomes. A closed-set source benchmark can also have appeared in model training.

## Provenance, rights and reconstruction

Mohammad Aliannejadi, Hamed Zamani, Fabio Crestani and W. Bruce Croft, “Asking Clarifying Questions in Open-Domain Information-Seeking Conversations,” SIGIR 2019, pp. 475–484. The source file is `data/qulac/qulac.json` at commit `89d156280b75b2107bec9d719bfcbab76e54ce96`, dated 2021-12-22. Its 3,799,709 bytes have SHA-256 `da3c775efcb88e0cb48a530445812ee2a896d36b443459c7847cfdcef8024838` and Git blob `64a60ea7d3c423b84772abb474384e2fd5f6b6fa`. The upstream repository has an MIT license for software and associated documentation, and its README attributes the facets to TREC. The license's coverage of this combination of TREC text and crowd responses is unclear. This distribution contains source IDs, derived judgments, aggregate measures, hashes and code. Verbatim source exchanges are reconstructed privately from the pinned file. [Paper](https://doi.org/10.1145/3331184.3331265) · [Upstream README](https://github.com/aliannejadi/qulac/blob/89d156280b75b2107bec9d719bfcbab76e54ce96/README.md) · [License](https://github.com/aliannejadi/qulac/blob/89d156280b75b2107bec9d719bfcbab76e54ce96/LICENSE) · [Data](https://github.com/aliannejadi/qulac/blob/89d156280b75b2107bec9d719bfcbab76e54ce96/data/qulac/qulac.json)

Run the following from this artifact directory with Python 3.9+ and a local private location for the upstream file. The scripts need only the standard library. The checksum manifest covers the public bundle. The first verification downloads an upstream copy for one bytewise comparison when `--check-remote` is supplied. Passing only the dataset path verifies the local content against both pinned digests.

```sh
sha256sum --check SHA256SUMS
mkdir -p ../private-qulac
curl -fsSL https://raw.githubusercontent.com/aliannejadi/qulac/89d156280b75b2107bec9d719bfcbab76e54ce96/data/qulac/qulac.json -o ../private-qulac/qulac.json
python3 study.py ../private-qulac/qulac.json ../private-qulac/build
python3 verify_independent.py ../private-qulac/qulac.json --original-build ../private-qulac/build --check-remote --out ../private-qulac/primary-replay.json
python3 score.py cases.json support-input.txt first ../private-qulac/scores
python3 sensitivity.py ../private-qulac/scores/observations.csv ../private-qulac/exploratory.json
python3 repeat.py build ../private-qulac/build ../private-qulac/repeat-build
python3 repeat.py score ../private-qulac/repeat-build/map.json repeat-first ../private-qulac/repeat-scores ../private-qulac/repeat-summary.json
python3 verify_repeat.py ../private-qulac/qulac.json --original-repeat ../private-qulac/repeat-build --out ../private-qulac/repeat-replay.json
python3 verify_distribution.py ../private-qulac/qulac.json
```

The independent verifier regenerates packets, checks gold assignments against source rows, recomputes the lexical ranking with separately written vector code and recalculates every primary summary and CSV value from the first outputs. The archived execution also compared all seven regenerated files byte for byte with the originals. [Independent replay](replay.json) · [Row-level scores](scores/observations.csv) · [Topic-level scores](scores/topics.csv) · [Normalized first outputs](scores/normalized-first.csv) · [Post hoc swap and stratification](scores/exploratory.json)

The repeat verifier independently checks option remapping, frozen output hashes and every matched topic outcome. The distribution verifier checks a public file allowlist, code-only response lines and normalized multiword overlap against all source rows for the chosen questions. These checks support the stated source-text handling. [Repeat replay](repeat-replay.json) · [Distribution check](distribution.json)
