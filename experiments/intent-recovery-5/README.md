# Recovering user intent from a compact handoff

Five GPT-6.2 Astra agents at ultra reasoning effort each developed a different way for a returning agent to recover a user's decisions. The strongest record readers in this experiment looked up evidence for the question and showed the user's words. Keeping the part that grants or limits permission turned out to be a separate problem.

| Experimental method | What it does |
| --- | --- |
| [Question retrieval](candidates/query.py) | Ranks live decisions by rare query terms, adjacent terms and partial word matches. Gives likely matches room for whole quotes. |
| [Coverage](candidates/coverage.py) | Chooses whole rows that add distinct terms, scopes or statuses. It can run before the next question is known. |
| [Quote first](candidates/provenance.py) | Ranks potentially relevant quotes, including competing scopes, and places source wording before the recorder's summary. Can display labeled excerpts. |
| [Two-stage lookup](candidates/active.py) | Finds an initial match, then follows replacement links, shared references and rival scopes to retrieve related evidence. |
| [Role-attributed dialogue](candidates/capture.py) | Returns attributable user and assistant turns from an explicitly supplied transcript. Has a separate record-only fallback. |

The baseline is Rumbo at `8788003`. All methods are opt-in experiments. The production prompt, hooks and compact view continue to use that baseline on this branch. These prototypes have different levels of support for checks and outcomes. Use the canonical CLI for normal ledger operations.

## Can a reader recover the decision?

In the first trial, readers received one question, three possible answers, an insufficient-evidence option and at most 1,500 characters of evidence. The second trial deliberately made rival rows look alike, placed the deciding information in the middle, and sometimes required joining several rows. Its author froze the fifteen cases before rendering them. Three of the fifteen had no determinate answer even in the full record.

| Saved-record view | First set, correct out of 20 | Hard set, correct out of 12 answerable | Hard set, abstained on 3 unresolved | Wrong selections across both sets |
| --- | ---: | ---: | ---: | ---: |
| Published compact view | 5 | 0 | 3 | 0 |
| Question retrieval | 20 | 9 | 3 | 0 |
| Coverage | 20 | 4 | 3 | 0 |
| Quote first | 20 | 10 | 3 | 0 |
| Two-stage lookup | 19 | 10 | 3 | 0 |

The misses on these two sets of record questions were abstentions. On the hard set the baseline abstained every time, including the three unresolved cases. A correct abstention alone cannot establish that the reader found the reason the decision was unresolved. Quote first and two-stage lookup missed the same two hard cases. One view showed two retired settings without the one that replaced them. The other showed current bindings for two accession numbers without connecting the original order to either number. [Primary answers](results/reader-verdicts.json) · [Hard answers](results/hard-verdicts.json) · [Hard-set design](fixtures/hard-design.md)

## What if the saved record is wrong?

Ten separate conversations tested lost or misrecorded assent, assistant recommendations, later corrections and accurate records as controls. Some faulty records repeat the same unsupported claim in both their summary and their quote field. The source-aware conditions all had access to the supplied dialogue.

| View | Correct | Wrong | Insufficient evidence |
| --- | ---: | ---: | ---: |
| Published compact record | 1 | 2 | 7 |
| Candidate using only the record | 1 | 3 | 6 |
| Most recent complete turns, both speakers | 4 | 0 | 6 |
| Most recent complete user turns | 3 | 0 | 7 |
| Role-attributed dialogue retrieval | 10 | 0 | 0 |

The clearest example is a bench moved from West orchard to East orchard. The record still sent it west. Labeling the stored quote unverified did not prevent a wrong answer. This trial deliberately includes bad records, so the error frequencies do not estimate their prevalence in production. [Exact views and options, gzipped JSONL](results/reader-verdicts.views.jsonl.gz)

## Do permission qualifiers survive?

One stress test changed only “now” to “not,” or changed the ticket color required for dispatch. Across 72 pairs at the 1,500-character cap, the quote-first prototype showed both decisive phrases on **66/72** pairs, two-stage lookup on **36/72**, and the published view on **18/72**. Two-stage lookup returned byte-identical views for 36 pairs with opposite permissions. Its excerpt marker warned that text was missing, but the pending action still appeared in both views. At the same cap, quote first also lost six affirmative qualifications. These measurements cover what was displayed. No downstream actions were taken. [Controlled comparisons, smallest observed collision and replay](qualifier-study/REPORT.md)

A follow-up repair kept complete decision clauses or requested the full source. On an independent set of 14 opposite-policy pairs, it improved paired recovery from **9 to 11** at 1,500 characters but dropped from **9 to 1** at 900. It requested the full quote for both sides of every pair at both caps. [Repair, missing clauses and raw independent results](quote_repair/README.md)

## Does source retrieval help on independently collected dialogue?

The MultiWOZ 2.2 test split provides human-authored travel role-play with annotated booking requests. On 896 eligible dialogues the role-aware renderer preserved the original user turn supporting the sampled final slot in **891**, compared with **845** for an all-speaker tail and **896** for a user-only tail. Every eligible user-only history fit within the cap. The simple user-only view was sufficient for this particular outcome. A response like “take the second one,” which may need the assistant's preceding alternatives, is outside this span-based measure. [Pinned corpus, sampling protocol, outcomes and reproduction](multiwoz/README.md)

## Does it still work when the user changes a word?

In 192 paired inventory questions, the actual record used one name for an item and the reader asked about the same item with a synonym, such as “rucksack” and “backpack.” Every row used the same kinds of words, IDs and labels. Switching to synonyms cut quote-first evidence recovery from **192 to 84 pairs** and two-stage lookup from **192 to 138**. Question retrieval retained **192/192** under both wordings. On synonym requests it showed all 12 entries at the named location in 382 of 384 views, leaving the final choice to the reader. [Prespecified comparison and replay](equal-salience/README.md)

## What the study supports

For a question about a crowded record, a quote-first view is a promising candidate to evaluate in the product. The experiments also identify a prerequisite for relying on it for authorization. If a shown excerpt lacks the clause that decides permission, open the complete source before acting. When the stored source itself is disputed, consult the original exchange if it is available. Do not infer the user's approval from an assistant recap. The evidence here does not establish a general improvement factor or any reduction in real-world error rates.

The five agents also served as readers in the first trial. In the hard trial the case author stepped out and the coordinator read one blinded packet. Assignments were counterbalanced. Readers saw a case once per trial, without version labels, scoring keys or the other views. Familiar output formats and answer options could cue a response. There was one reading per arm per case. Exact evidence snapshots and rationales are supplied so others can challenge the scores. The tests use English-dominant synthetic cases and one sampled public domain. The sustained tests use deterministic renderers; the generated cases are not model judgments. [Design](PROTOCOL.md) · [OpenAI, Anthropic and Google research behind the tests](RESEARCH.md) · [Earlier research and sources](../../docs/INTENT-HANDOFF.md)

The [6:16 a.m. Central checkpoint](results/checkpoint-0616.json) fixes the SHA-256 of the first 6,554 timestamped batches while the second run was still underway. After downloading the final log, verify that prefix from this directory with `gzip -dc results/batches.jsonl.gz | head -n 6554 | sha256sum`.

## Four-hour generated test

The sustained run tested **908,080 distinct paired inputs** with **9,080,800 renderer calls**. There were **0 structural failures**. Each seed has two alternative decisions. The measured score records whether each view retained its own changed identifier. [Results by method, measured duration and raw checkpoints](results/soak.md)

## Reproduce a comparison

Run these commands from this directory with Python 3.12 and the standard library.

```sh
python try_view.py ../../rumbo/tests/fixtures/workshop.json --arm query --question "Which time is approved?"
python score_readers.py --verify-published
python reader_packets.py /tmp/rumbo-reader-packets
python reader_packets.py --hard /tmp/rumbo-hard-packets
python soak.py --seed 2026120100 --count 20
```

To try dialogue retrieval, use `--arm capture_source --turns /path/to/dialogue.json` with a local JSON array of role/content messages. Only explicit inputs are read. The compact alternatives do not change the record.
