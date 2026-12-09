# Equal-salience inventory probe

Changing a question from a recorded noun to its synonym reduced the provenance renderer from 192/192 to 84/192 paired successes and the active renderer from 192/192 to 138/192. The query renderer retained all 192 pairs in both conditions. For synonym questions it displayed all 12 entries at the named location in 382 of 384 individual views and 11 in the remaining two. A reader still had to identify which entry the synonym referred to.

| Renderer | Named noun, pair retained | Synonym, pair retained | Named noun, pair excludes rival | Synonym, pair excludes rival |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 59 | 59 | 38 | 38 |
| Query | 192 | 192 | 0 | 170 |
| Coverage | 59 | 59 | 48 | 48 |
| Provenance | 192 | 84 | 0 | 57 |
| Active | 192 | 138 | 0 | 116 |

Every column has 192 paired cases. Success requires an evidence line containing the correct subject, location and tag in both counterfactual views. The two tags exchange places between the target and a competing location for the same subject. A view can expose both tags with their correct scopes. The last two columns measure the stricter outcome in which both sides also omit the competing tag. In the named condition the three question-sensitive methods retained both correctly scoped alternatives in every pair, which explains their zeroes in the third column. No renderer gained a new paired success when the question switched to the synonym.

Each case uses all 48 combinations of 12 subjects and four locations. Each item has a randomly drawn ID and tag of uniform shape. Status, position quartile and wording style are balanced over targets, and every row uses the same generation rules. A case’s two questions differ only in the noun phrase. Each renderer saw the question, the complete record and the 1,500-character budget. Four quartiles, 12 subject pairs and four locations give 192 counterfactual histories. Crossing the left/right version, named/synonym wording and five renderers yields 3,840 views. The package uses no model calls and contributes no hours to the timed campaign. [Prespecified design](PROTOCOL.md)

The probe tests availability of a short explicit lookup in structured synthetic records. The location is always named verbatim in the question, and only 12 short entries share it. A longer record within one location or a paraphrase of both subject and location could change all three question-sensitive methods’ scores. The entries mix statuses while the question asks for a recorded tag. This study does not score understanding of modality or status. The post-hoc count of full location-matched quotes explains the query result without assuming the method understood any synonym. All original fixture and view hashes and all prespecified outcomes matched on replay under a different Python hash seed.

```sh
python probe.py --experiment /path/to/experiments/intent-recovery-5 --out /tmp/equal-salience-results
```

When installed as a subdirectory of the checked-in experiment, `--experiment` defaults to its parent directory. The runner verifies the character limit, input immutability, balanced target strata and counterfactual swaps. The aggregate includes stratum counts and implementation hashes, and the events contain replay seeds, individual output hashes and scores. [Replay](probe.py) · [Aggregate counts](results/results.json) · [Per-case results](results/events.jsonl)
