# When may a better-rated plan miss a requested feature?

A feasibility-aware ranker and a ranker that also considered unverified entries agreed on all 24 development decisions. On 288 held-out decisions from raw instructions, checking whether the winner could change raised the score from **202 to 232**. It recovered 32 decisions and lost two. Both lost decisions had a determinate winner that the second ranker unnecessarily tried to verify. Both rankers made four recommendations that expressly breached the user's terms. [Results and per-case decisions](results.json)

In one venue shortlist, A had a travel burden of 0 and neither accessibility feature. B and C had a staffed lift, with burdens of 61 and 59. None had a step-free entrance. Requiring the entrance ruled out all three venues. Using it only to break ties selected A. Accepting a staffed lift when no entrance was available selected C. The shortlist and scores stayed fixed while the user's words changed. This tests choosing among competing plans with the complete instruction in view. Earlier Rumbo studies tested recovery of evidence or numerical limits. [Venue requests and shortlist r02](challenge.json) · [Reference criteria](challenge-key.json)

## Held-out choices

There were 18 English instructions across six new domain and wording families, each applied to 16 shortlists. Every family included all three instructions. Of the 288 reference outcomes, 168 named a settled winner, 36 ruled out every option and 84 required checking catalogue evidence. All-three counts require the reader to answer all three versions correctly for one shortlist.

| Raw-text policy | Exact / 288 | All three / 96 | Settled winner / 168 | Empty / 36 | Correct evidence check / 84 | Confirmed breach / picks | Additional possible breaches |
|---|---:|---:|---:|---:|---:|---:|---:|
| Weighted, 20-point credit | 153 | 18 | 123 | 30 | 0 | 45/210 | 26 |
| Weighted, 50-point credit | 158 | 18 | 128 | 30 | 0 | 26/210 | 39 |
| Weighted, 101-point credit | 167 | 24 | 137 | 30 | 0 | 9/210 | 35 |
| Feasibility first | 202 | 36 | 137 | 30 | 35 | 4/175 | 5 |
| Check bounds on the winner | 232 | 48 | 135 | 30 | 67 | 4/141 | 1 |

The 50-point ranker let an attractive rating compensate for a missing mandatory feature. Its 26 confirmed breaches comprised 15 must-have and 11 conditional-substitute cases. At 101 points the credit outweighed the entire rating range for a confirmed feature. When evidence was missing, the ranker discounted the credit, which still allowed prohibited picks. Feasibility first dropped unconfirmed alternatives and picked the best confirmed option. For example, a confirmed staffed lift qualified only if another venue lacked a step-free entrance. The uncertain entry controlled permission to take the fallback. Checking the range of possible ranks captured that dependency. [Frozen comparison rules](PROTOCOL.md) · [Policies](policies.py)

On picks that obeyed the user's terms in every completion, the 50-point ranker achieved the best allowed preference outcome on 143/145, feasibility first on 151/166, and the bounds ranker on 135/136. These fractions condition on what each method chose. The settled-winner column above includes missed opportunities. A confirmed breach means the selected plan was forbidden in every possible completion of the missing cells. A possible breach means it was forbidden in some completions. Explicit fallback eligibility includes the requirement that no primary is available.

## What the readers missed

The common text reader understood 14/18 challenge instructions exactly. It failed to classify “finish level,” “can only use,” and “only when every candidate lacks.” All policies asked the user about each of those instructions on all 16 shortlists, for 48 user questions apiece. On a fourth instruction, “An escrow copy is a permitted substitute if none of the services has local export,” the reader took the first feature mentioned as primary. That reversal caused every confirmed breach by the bounds ranker. On archive r09 and r16, it also made uncertain escrow evidence look decisive despite a settled export plan. Feasibility first happened to pick the intended plan on both. The bounds ranker's exact scores were 80/96 on must-have, 80/96 on tie-only and 72/96 on conditional-substitute instructions. [Held-out wording](challenge.json) · [Extraction traces](results.json)

When given the author's parsed intent, the 50-point, 101-point, feasibility-first and bounds rankers scored 192, 204, 246 and 288 out of 288. This isolates the decision rule under supplied semantics. An independent implementation that enumerates possible attribute values checked the handwritten decision key. One investigator authored the prompts and labels. The six language families and 16 reused offer layouts are the relevant units for generalization. Catalogue facts are independent booleans, ratings are known integers, and the user asks for a determinate winner. There are no human or production-agent observations in this lane.

## Cost of checking

The bounds ranker requested catalogue verification 69 times and user clarification 48 times. Of its 117 reviews, 36 occurred when the answer was already settled or the shortlist was empty. Feasibility first requested 35 evidence checks and 48 user clarifications, including 34 unnecessary reviews. Some user clarifications came on cases that actually needed a catalogue check. The exact scores distinguish those actions.

| Raw-text policy | Expected breach count | Lost rating points across 288 cases | Reviews | Mean loss at review cost 1 / 10 |
|---|---:|---:|---:|---:|
| Weighted, 50 points | 45.75 | 35.5 | 48 | 16.175 / 17.675 |
| Weighted, 101 points | 26.75 | 303.5 | 48 | 10.509 / 12.009 |
| Feasibility first | 6.5 | 303.5 | 83 | 3.599 / 6.193 |
| Check bounds on the winner | 4.5 | 18 | 117 | 2.031 / 5.688 |

This illustration weights unknown binary facts equally, charges 100 points per breach and assumes each review resolves the case perfectly in one interaction. Neither completion probabilities nor user costs were observed. Charging 500 per breach at review cost 10 gives mean losses of 15.220 for feasibility first and 11.938 for bounds. At a 100-point breach penalty, the ordering reverses when a review costs more than 14.28 points because bounds incurs 34 extra reviews. The stored results give each loss component, review type and family breakdown. [Scoring code](evaluate.py) · [Full results](results.json)

## Replay

Run in this directory with Python 3.9 or later. The first manifest covers the protocol, methods, scorer and development set frozen before challenge construction. The second covers the challenge and key frozen before scoring. The scorer recomputes the references by enumeration and checks each prediction under reversed display order.

```sh
sha256sum -c pre-challenge.sha256
sha256sum -c challenge.sha256
PYTHONDONTWRITEBYTECODE=1 python3 evaluate.py --out /tmp/rumbo-preferences-results.json
cmp /tmp/rumbo-preferences-results.json results.json
```
