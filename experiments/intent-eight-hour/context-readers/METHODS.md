# Downstream reader design and replay

The earlier [context-window experiment](../context-window/README.md) asked whether returned source spans contained a captured reply and all author-designated antecedents. Here, fresh readers answered questions using the actual frozen outputs of four retrieval methods. Each view showed the saved quote and any excerpt, with turn roles in chronological order. All readers saw the same open fact question and open context question for a given target. They saw no source locator, method name or verification badge.

| Reader view | Visible material |
| --- | --- |
| Record | Saved short user quote |
| First match + one | Saved quote and the first matching user turn, with the preceding turn |
| Verified + one | Saved quote and the original user event, with the preceding turn |
| Verified + three | Saved quote and the original user event, with up to three preceding turns |

Sixteen fresh sessions each saw one reply per transcript across eight unrelated transcripts. Every session saw two views of each type, always on different transcripts. Both the ordinary evidence-aware prompt and a more explicit abstention prompt covered every target under every view. The abstention prompt warned that a short reply can recur and asked the reader to withhold an unsupported referent while answering any known fact. This comparison used one answer per target, view and prompt. The ordinary prompt was itself instructed to identify missing information.

Two independent panels each assessed all 128 original responses. Each panel consisted of four separate fresh sessions. Judges received the true source and target, the author's original answers, the actual visible excerpt and the reader's text. The masks suppressed prompt, lookup method, strict-span score, paired responses and other judges' work. Judges could infer some display conditions from excerpt length and a repeated case could appear in a judge's packet. Filesystem isolation relied on the one-packet instructions and fresh, non-inherited contexts. Results reflect related model sessions, one synthetic source author and a reused bank of 16 short replies.

The [protocol](design/PROTOCOL.md), [rubric and reader prompts](design/prompts.json), [masked allocations](design/allocation.json), [source snapshots](design/source) and [freeze manifest](design/freeze.json) were registered before reader dispatch. Draft branch commit `52e86d047ebeda1dd2682c6f4daeac6178c15dfa` contained the frozen design. [Publication receipt](evidence/remote-seal.json)

The [transport ledger](evidence/transport.jsonl) records when the coordinator observed each dispatch and first return and their hashes. Two slot requests, one for a reader and one for a judge, were rejected before exposure. Each original packet was then sent to a fresh session. [Capacity observation](evidence/capacity-events.jsonl)

From this directory, Python 3.9 or newer can reproduce the judgment joins, the counts and all reader and judge packets. Replay uses the archived responses and preserves their original wording.

```sh
PYTHONDONTWRITEBYTECODE=1 python run.py replay
python receipt.py verify
PYTHONDONTWRITEBYTECODE=1 python verify_independent.py
sha256sum --quiet -c SHA256SUMS
```

The [independent verifier](verify_independent.py) requires the adjacent original context-window evidence folder. It cross-checks its source snapshots and prior coverage against that study. It reads the new trial’s original returns, identifies the exact reader and judge evidence for every case, and reproduces all 15 aggregate groups without importing the primary scorer. [Audit receipt](evidence/independent-audit.json)
