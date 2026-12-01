# Full reading on the 28-case transfer set

A fresh blinded model reader matched **28/28** on action, current/historical IDs and verbatim recorded quotations. All 13 direct reports cited an entire human turn. The strict whole-turn composite was also **28/28**. Every second-set item had an entire-turn source match by design, in contrast to eight sentence-level excerpts in the first set. This comparison was commissioned after the deterministic results were known. The reader saw only the new case inputs. Its predictions were sealed before grading. A separate scoring implementation reproduced its primary and strict results. [One-pass predictions](predictions.json) · [Independent static score](independent-scores.json)

The same mechanical routing rule used in the first study sends only `review` packets to full reading and retains the helper's direct reports and no-matches. The narrower veto's five reviews were all correct, so substituting full judgments added no correct answers. Its seven incorrect direct reports escaped review. The earlier positive gate sent 16 packets to review and recovered all seven settled answers it had withheld. It still directly reported three unsupported answers. Packet counts model the decision to seek full reading and carry no measured latency or token cost. [Policy and scoring](SCORING.md) · [All case IDs and scores](results.json)

| First reader | Full cases selected | Joint matches after substitution | Unsupported reports afterwards |
|---|---:|---:|---:|
| Previous v2 | 0/28 | 16/28 | 12 |
| Broad comparator | 3/28 | 17/28 | 11 |
| First parameter-aware rule | 16/28 | 25/28 | 3 |
| Narrow veto | 5/28 | 21/28 | 7 |
| Full reading throughout | 28/28 | 28/28 | 0 |

These are conditional outcomes from one blinded pass over a manufactured challenge. They do not measure the behavior or cost of a deployed assistant. Reproduce both scorers from this directory.

```sh
sha256sum -c SHA256SUMS
python3 -B score.py --out /tmp/rumbo-transfer-reader.json
python3 -B secondary_audit.py --out /tmp/rumbo-transfer-reader-audit.json
```
