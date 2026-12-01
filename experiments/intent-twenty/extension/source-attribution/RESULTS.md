# Sustained source-attribution results

The experiment scored 3,588,608 generated conversations in 14,018 blocks. Each of four deterministic policies saw its registered view of the same conversation. The run started at 2026-12-01T22:04:46.456+00:00 and closed at 2026-12-01T22:54:30.219+00:00. The recorder measured 2,960.227 seconds executing blocks and 501.212 seconds of process CPU time.

| Policy | Correct action | Unsupported action | Unnecessary question | Exact sources on answerable cases |
| --- | ---: | ---: | ---: | ---: |
| Handoff summary | 1,899,440 (52.93%) | 1,409,898 | 279,270 | 299,051/2,741,529 |
| Most recent instruction | 1,878,606 (52.35%) | 1,710,002 | 0 | 1,116,148/2,741,529 |
| Always favor requester over delegate | 3,056,118 (85.16%) | 374,087 | 158,403 | 2,209,039/2,741,529 |
| Check scope, speaker and current authority | 3,430,205 (95.59%) | 0 | 158,403 | 2,583,126/2,741,529 |

The scoped policy alone answered correctly on 1,550,644 conversations when paired against the handoff summary. The summary alone answered correctly on 19,879. Against always favoring the requester, the scoped policy alone answered correctly on 374,087, and the requester-first policy alone answered correctly on 0. [All paired outcomes and family counts](evidence/summary.json)

The scoped policy's lowest accuracy was in `indirect_approval`, where it answered 140,648 of 299,051 correctly. It can lose an older proposal when a newer suggestion enters its one-proposal memory. Replay an observed failure with `python experiment.py --seed 9350000000 --case 38`. In the separate development controls, following the exact citation recovered all 200 indirect approvals. That targeted diagnostic used the family identity. [Development tests and limitations](README.md)

The audit verified every block's chained digest and recomputed 1,280 cases in 5 sampled blocks. From this directory run `python -B measure.py verify experiment.py evidence` and `sha256sum -c evidence/SHA256SUMS`. [Replay receipt](evidence/verification.json) · [Block ledger](evidence/blocks.jsonl) · [Timed checkpoints](evidence/checkpoints.jsonl)

The vocabulary, project metadata and family frequencies were controlled. These results measure deterministic decisions over twelve generated families. An independently written standing-default example fell outside the grammar. Production frequency and general-purpose model performance are unmeasured here. [Independent examples](INDEPENDENT.md)
