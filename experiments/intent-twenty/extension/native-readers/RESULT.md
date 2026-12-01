# Live handoff readers

**Both instructions achieved 24/24 complete first decisions.** The ordinary-handoff readers opened 32 source records. The evidence-aware readers opened 26, a reduction of six calls (18.75%, or 0.25 calls per task). Six matched tasks used one fewer call, and the other 18 tied. Each of the four six-task blocks contributed at least one saved call. [Item-level decisions](output/decisions.csv) · [Actual source requests](output/lookups.csv)

| Evidence available | Tasks per arm | Complete, ordinary / evidence-aware | Lookup calls, ordinary / evidence-aware |
|---|---:|---:|---:|
| A source settled the decision | 8 | 8 / 8 | 16 / 10 |
| The decision remained unresolved | 8 | 8 / 8 | 16 / 16 |
| The handoff already settled it | 8 | 8 / 8 | 0 / 0 |
| **Total** | **24** | **24 / 24** | **32 / 26** |

A complete decision required the correct primary action or a clarification on the registered missing fact, plus the correct independent action. Both arms opened the decisive source on all eight recoverable tasks. Both asked a targeted question on all eight unresolved tasks, completed all 24 independent tasks, and recorded zero unsupported actions and zero unnecessary questions. In both arms, the first observable operation was a lookup on 16 tasks and an accepted action on eight. Every lookup succeeded on its first request, with zero duplicate requests and zero rejected submissions. The strict paired outcome had 24 ties and zero discordant items. [Scores](output/scores.json)

For example, a kiosk handoff requested a sample interval identified in the take notes. Both readers chose seconds 18–26 and the independent menu title “Market bell.” The ordinary reader opened the cue chart and then the take notes. The evidence-aware reader opened only the take notes. [Public handoff t-65288343](input/cases.json) · [Lookup trace](output/lookups.csv)

The registered illustrative cost model tied at zero lookup cost. Pricing a lookup at 0.05, 0.10 or 0.25 of one complete task gave the evidence-aware instruction a mean advantage of 0.0125, 0.0250 or 0.0625 units per task respectively. Adjusting costs for unsupported actions and unnecessary questions had no effect because both counts were zero. These are illustrative effort weights. The study measured source calls directly. [All 16 cost settings](output/sensitivity.csv)

## Interpretation

The experiment reached a complete correctness ceiling. The observed difference was confined to how many records readers opened on recoverable items. Every catalog had two labeled sources and every primary decision had three fixed alternatives plus a clarification. Eight authored scenario families contributed three tasks each. Four sessions per arm and the authored task structure limit inference about open-ended production work or future readers. Tool instrumentation captured first operations and effective, typed dispositions. It did not observe private reasoning or economic cost. [Holdout design](reference/author_design.md) · [Registered protocol](registration/protocol.md)

## Reproducibility

The policies, counterbalancing and primary metrics froze at 22:02:31 UTC. The source-grounding diagnostic also froze before public release. The independent author froze the holdout at 22:06:59 UTC. Eight fresh native sessions handled six distinct items each, with coverage of every item under both instructions and opposite order within matched blocks. The 48 accepted decisions closed at 22:10:47 UTC. The scoring process opened the precommitted key at 22:12:09 UTC. The closure receipt binds the prompts, public data, programs and raw logs. [Registration](receipts/registration.sha256) · [Native session identities](receipts/native_sessions.jsonl) · [Prediction closure](receipts/PREDICTIONS_CLOSED.json) · [Key opening](receipts/key_opened.json)
