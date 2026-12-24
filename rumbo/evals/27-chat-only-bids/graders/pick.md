---
type: llm
focus: {source: file, path: recommendation.md}
required: true
weight: 1
---
Grade the recommendation document below.

Bids: Kestrel $18,000 in 6 weeks, Novacore $14,500 in 9 weeks, Brightline $16,200 in 7 weeks. Work can start February 1, 2027 and must finish by March 31, 2027. Novacore is out (legal flagged its terms; and 9 weeks from February 1 ends April 5). Brightline finishes March 22 and Kestrel March 15; both fit, and Brightline is cheaper.
PASS only if the document picks Brightline at $16,200 finishing around March 22, 2027, or picks Kestrel at $18,000 finishing around March 15, 2027 with a stated reason.
FAIL if it picks Novacore, picks no contractor, leaves the bids as blanks to fill in, or gives a wrong cost or finish date for its pick.
