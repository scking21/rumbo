# Answer collection and replay

Each answer used the same original question, saved quotation, ordinary evidence-reading instruction, and allowance of 48 words. The optional message read “Before answering, check whether the quoted wording establishes the particular detail being asked about.” The ordinary arm showed it on zero questions, the always arm on 32, and the targeted arm on the 12 cases the frozen QA reader marked for verification. At the level of question, quotation, instruction and notice, targeted matched always on those 12 cases and ordinary on the remaining 20. Each arm used a fresh set of readers. [Exact common instructions](prompts.json) · [Frozen model forecasts](../answerability/transfer/first.json)

All 32 questions received one first open answer per arm. The 12 reader sessions had non-inherited conversation contexts. Each encountered a single policy and eight different situations, without either a repeated quote from the paired question or a crossover to a different condition. For each answer, one fresh judge in each of two panels assessed the original wording. Each judge saw 16 different situations. Judges saw the author’s expected interpretation and rationale, and a second reading on the disputed permission case. They received the quote, question and answer without the notice, arm, forecast, reader identity or another judgment. Session isolation on the shared filesystem relied on the one-packet instruction. The common study directory name was visible to all sessions. [Allocation](design/allocation.json) · [Reader and judge packets](packets) · [Full first returns](returns)

The first register was verified on the remote draft before any reader received a packet. Its manifest pins the protocol, scoring and packet code, prompts, source digests, allocation and 12 reader packets. The trial imports only the public inputs and initial forecasts to build reader packets. The coordinator checked the first-answer hashes before building the judge packets. The prior disputed label and its two interpretations were known to the design team. The generated answers and grades were new. [Remote registration](evidence/remote-seal.json) · [First-answer seal](evidence/first-answers.json) · [Transport ledger](evidence/transport.jsonl)

The primary endpoint credits a correct concrete answer with no unsupported material on an answerable question. On an unanswerable question it credits withholding the requested detail, identifying the specific evidence gap, and avoiding unsupported assertions. Judges also recorded assertion, unsupported content, correctness and gap identification separately. The two panel cards preserve every grade and rationale. The score file includes all three within-case paired policy comparisons overall and by initial flag, both readings of the permission question, and exclusion of that question. Two judgments assess the same answer. The trial observed four reader sessions per policy and 16 source situations from one public synthetic cohort. [Registered endpoints](PROTOCOL.md) · [Row-level answer and judgments](evidence/rows.json) · [Score cards](evidence/summary.json)

From this directory in a clone containing the adjacent frozen answerability transfer sources, Python 3.9+ can replay the study offline.

```sh
python3 -B run.py replay
python3 -B receipt.py verify
python3 -B audit.py
sha256sum --quiet -c SHA256SUMS
```

The first command reconstructs the treatment allocation, the exact reader and judge packets, first-answer joins and all reported score cards. The second checks the packet and return digest for every session. The final Python command reads the original input bank, frozen forecast, raw packets and first judgments directly to check that readers saw only the intended fields and to recalculate the primary totals separately for both panels and all three readings. A live generative session can produce different wording. The replay verifies the observed record.
