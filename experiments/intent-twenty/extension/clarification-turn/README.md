# Using the requester's answer

Four fresh native readers made 32 first decisions, one version of each of eight handoffs per reader. After a standardized clarification, they selected the correct primary and still-pending independent operation in **32/32** cases. Every domain passed all four versions, including the two that required different concrete actions. [Frozen protocol](PROTOCOL.md) · [First submissions](responses) · [Per-case scores](results.json)

| Requester's follow-up | Cases | Both operations correct | Word-overlap rule, primary only | Always wait, primary only |
| --- | ---: | ---: | ---: | ---: |
| Settled the preference | 16 | 16 | 5 | 0 |
| Answered about a different detail | 8 | 8 | 6 | 8 |
| No reply available | 8 | 8 | 8 | 8 |

For example, a soundwalk editor replied, “Just the sound of the water this time. Leave my voice out.” The reader selected the fountain-only cut. Across the two open conditions readers asked a question in all sixteen cases and kept the independent task moving. All sixteen questions also passed the case author's lexical check for the missing detail. [Requester replies](public/replies.json) · [Registered answer key](key/gold.json)

These cases isolate whether a native reader can use a preference once it arrives. The reply author had no access to reader results. Each reader saw supplied choices, two source records and a single unresolved preference. The eight domains reached a ceiling, and the controls repeat a known fact or give no reply. This design cannot estimate the gain from a new prompt, the quality of a question written by the model, or live user follow-through.

From this directory run `sha256sum -c SHA256SUMS`, then `python -B score.py | cmp - results.json`. The scorer reconstructs the four packets, checks the response and answer-key hashes, binds both selected operations to target, field and value, and reproduces the comparison. [Pre-reading registration](registration.json) · [Prediction closure](PREDICTIONS_CLOSED.json) · [Original author bundle](key/author-freeze.tar.gz)
