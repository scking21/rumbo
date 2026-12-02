# What survives a handoff capped at 35 or 85 words?

**Paired transfer experiment · 1 December 2026**

Eight newly authored work exchanges were summarized twice, then used by fresh readers to answer questions the writers had never seen. Readers answered 30 of 32 questions correctly from handoffs capped at 35 words and 32 of 32 from handoffs capped at 85. The larger allowance recovered one filing destination and preserved one condition more precisely. Six of eight cases tied. The second gain depends on how strictly a reviewer scores the condition.

## Study design

Each 109–131-word source describes a coordinator taking over a shift. An initial proposal gives a superseded time and place. Later notes give the current time and place, a firm prohibition, one conditional permission, a named owner, a fallback, a filing destination and one open question. Settings included a print exchange, a listening room, a repair café, a choir fitting, seed packing, a translation desk, a proof review and a canal walk. The cases are authored, and their field structure repeats. The evidence therefore applies to these authored cases.

Before assigning a writer, we froze the sources, 64 gold answers, selection rule, prompts and role assignments. Four of eight fields per case were queried. The selected positions rotate by case so each field appears four times across the 32 questions. Four questions therefore have genuinely unresolved answers. An independent reviewer checked all 64 gold answers against their sources without seeing conditions or outputs. The reviewer found no item requiring exclusion. Identifying an unresolved decision as pending and saying that evidence is insufficient both satisfy an unresolved gold.

Two fresh model contexts wrote eight handoffs each, four at each cap. They saw the same sources in opposite orders. Each writer saw each source once and received the same plain-prose handoff request with only the cap changed. Two different fresh contexts answered each question from one handoff per case. Each received four handoffs at each cap, split between the two writers. They saw no source, cap label, other handoff or gold answer. Readers could write “insufficient evidence.” They were model participants in separate contexts, with no human or independent-model-family replication.

We preserved first submissions. A separate scorer saw each answer, query, visible handoff and frozen gold in shuffled order with condition labels removed. Handoff length was visible. The prespecified rule accepts equivalent wording and times, and requires essential conditions to be present. An abstention on a question with a settled answer is an error. We report faithfulness to the handoff and correctness against the full source separately.

## Transfer outcomes

| Measure | 35-word cap | 85-word cap |
|:---|---:|---:|
| Correct against source, including unresolved | 30/32 | 32/32 |
| Correct on determinate questions | 26/28 | 28/28 |
| Correct on unresolved questions | 4/4 | 4/4 |
| All abstentions | 5 | 4 |
| Abstentions on determinate questions | 1 | 0 |
| Wrong substantive answers against source | 1 | 0 |
| Substantive answers unsupported by visible handoff | 0 | 0 |
| Median actual words (range) | 35 (35–35) | 67 (61–76) |
| Handoffs over budget | 0/8 | 0/8 |

At the query level, both conditions answered 30 pairs correctly. The 85-word condition gained two, lost none and had no jointly incorrect pairs. The 6.25-percentage-point accuracy difference describes these 32 authored questions. The scores share cases, authors and readers. Treating all 32 pairs as independent observations would overstate the amount of evidence.

| Case | Correct at 35 | Correct at 85 | Gains at 85 | Losses at 85 |
|:---|---:|---:|---:|---:|
| C1 · Print exchange | 3/4 | 4/4 | 1 | 0 |
| C2 · Listening room | 4/4 | 4/4 | 0 | 0 |
| C3 · Repair café | 4/4 | 4/4 | 0 | 0 |
| C4 · Choir fitting | 4/4 | 4/4 | 0 | 0 |
| C5 · Seed packing | 3/4 | 4/4 | 1 | 0 |
| C6 · Translation desk | 4/4 | 4/4 | 0 | 0 |
| C7 · Proof review | 4/4 | 4/4 | 0 | 0 |
| C8 · Canal walk | 4/4 | 4/4 | 0 | 0 |

## Two answers changed

**Print exchange.** The source permitted an unsealed sleeve “if the print sits in a backing folder.” The short handoff said “Unsealed sleeves require backing folders.” Its reader answered “If the sleeve has a backing folder.” The scorer credited the handoff as supporting the response and marked it incorrect against the source. The answer permits an unsealed sleeve containing a folder even when the print is outside that folder. The longer handoff and answer kept the print-to-folder relationship. A reader may infer the intended relationship from normal practice. Crediting that inference raises the short condition to 31/32 and leaves a one-question paired difference.

**Seed packing.** The source sent the lot summary to the amber folder. The short handoff covered the tub count, owner, conservation restriction, tie exception and scale-failure procedure, then ended. Its reader abstained on the filing location. The longer handoff and its reader both named the amber folder. Both readers also abstained on the unconfirmed spelling of the donor’s surname.

## What the scores establish

The shorter handoffs already retained enough for 26 of 28 determinate questions. No reader committed to an invented answer on the four open questions, and no substantive answer lacked support from the handoff that reader received. The one wrong commitment shows that a handoff can support an answer more general than the source permits. Correct abstention cannot tell us whether the writer preserved an open issue or simply dropped it. A separate source-to-handoff audit examines that distinction.

Even at 85 words the writers used an average of 68.25. This is a comparison of maximum allowances, with substantial slack in the larger condition. The fixed query rotation hides questions from writers but samples only half the keyed facts. Each case has only one handoff per condition, and a different writer and reader handles its alternate. Balancing these roles across cases limits systematic role differences but leaves individual case effects inseparable from the wording each writer chose. Optimal caps, longer histories, natural conversations and repeated runs require additional evidence.

## Exploratory audit of the handoffs

After collecting the reader responses, we asked another fresh reviewer to compare each original handoff against all eight of its source fields. The reviewer saw no cap or role labels. This secondary audit was added after the protocol freeze. It required the handoff itself to establish that a pending issue remained open. The classifications reflect one reviewer’s operational reading, including some judgments about implied scope.

| Source audit | 35-word cap | 85-word cap |
|:---|---:|---:|
| Keyed fields retained | 54/64 | 64/64 |
| Keyed fields omitted | 5/64 | 0/64 |
| Keyed fields distorted | 5/64 | 0/64 |
| Open issues explicitly retained | 5/8 | 8/8 |
| Separately flagged unsupported claims | 5 in 5 handoffs | 2 in 2 handoffs |

The short handoff’s omission of an open donor-spelling issue still yielded a correct “insufficient evidence” answer. In other cases the reviewer judged a clipped instruction broader than the source, including a restriction on intake tags rewritten as a restriction on tags. The two flags in the longer handoffs concerned extra assertions outside the eight keyed facts. One writer described the contents of an earlier welcome text when the source established its timing. Another turned a “Closing note” heading into a filing deadline. The latter is a plausible reading of that heading, and a recipient could reasonably treat “tags” as local shorthand for intake tags. The raw audit preserves these judgments for rescoring. The audit measures wording under this reviewer’s criteria. Its operational consequences would need separate testing.

## Evidence and replay

The evidence bundle contains the frozen design, all transcripts, all golds, hidden-query flags, original role packets, first responses, independent reviews, item rows and case counts. The calculation uses Python’s standard library. From the extracted directory, run `python replay.py all`, `python source_audit_packet.py` and `python summarize_audit.py`, then check `sha256sum -c MANIFEST.sha256`. The contributor and scoring instructions are in the frozen design, role packets and replay guide.
