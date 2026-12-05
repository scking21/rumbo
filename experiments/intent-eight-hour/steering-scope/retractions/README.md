# Undoing an older assignment after two later instructions

Of **52,488** three-update histories, **30,240** produced different final owners under at least two reasonable meanings of retracting the first assignment. In **6,372** histories all three final boards differed. A complete log of the observed boards always identified the answer to “put that job back with its original owner now.” It did not always identify what newer instructions would have done if the first assignment had never been made. [Exhaustive counts](evidence/summary.json)

The [preceding live-queue experiment](../successive/README.md) showed that a blanket undo could erase a second, still-valid change. This bounded enumeration goes further back. It starts from every assignment of three jobs to three owners, changes one job's owner, then applies any two instructions from a fixed alphabet. A later instruction may name an owner, take the current owner of another job, or swap two jobs. Explicit confirmations that leave the board unchanged still count as instructions.

## The requested correction decides the result

| Reconstruction policy | Restore original job owner *now* | Withdraw first instruction, keep later concrete assignments | Withdraw first instruction, rerun later rules |
| --- | ---: | ---: | ---: |
| Restore the entire original board | 17,928 | 8,496 | 9,612 |
| Reset only the first field on the live board | 52,488 | 30,132 | 22,572 |
| Replay only later cells that visibly changed | 40,050 | 42,570 | 31,302 |
| Replay all later targeted values, including confirmations | 30,132 | 52,488 | 37,908 |
| Re-evaluate the two later instructions | 22,572 | 37,908 | 52,488 |

Each cell counts exact agreement across all three jobs, out of 52,488. The three perfect scores are consistency checks: those policies implement their corresponding requests by definition. The cross-column differences show the cost of using the wrong interpretation. These are scripted operations with a specified outcome. This study did not test a model's ability to understand the words “undo that.”

In one stress case the jobs initially had owners **B, C, A**. The first instruction gave the third job to B. A later instruction swapped the first and third owners, who were then both B. Another later instruction explicitly gave the third job to B. Neither later update visibly changed the board. Resetting the third job now gives **B, C, A**. Removing the first instruction while keeping the actual later assignments gives **B, C, B**. Removing it and replaying the swap and final assignment on the corrected history gives **A, C, B**. The same unchanged historical snapshots concealed two distinct actions. [Deterministically selected histories](evidence/stress-bank.json)

## How much can a change log tell a reader?

The log was unusually generous. It included the whole initial board, the named first assignment, and the full resulting board after each later instruction. The later instructions themselves were withheld. The 52,488 traces collapsed to 13,230 distinct observations.

| Requested result | Observations consistent with different answers | Traces in those observations | Best possible exact count for a deterministic always-answer rule |
| --- | ---: | ---: | ---: |
| Restore original owner now | 0 | 0 | 52,488 / 52,488 |
| Preserve later concrete assignments | 1,674 | 21,276 | 44,730 / 52,488 |
| Re-evaluate later instructions | 4,662 | 31,932 | 36,774 / 52,488 |

The last column counts the most frequent correct answer within each observation class, using evaluator labels. It is an optimistic information bound under the deliberately uniform enumeration. A real reader cannot use that answer key. The saved witnesses retain pairs with identical visible histories and distinct required corrected states. [Collision examples](evidence/collision-witnesses.json)

## Reproduction

The [registration](https://github.com/scking21/rumbo/blob/05b1f5e2dab8281d3a8a7b94e271e52d764ba3de/experiments/intent-eight-hour/steering-scope/retractions/PROTOCOL.md) fixes the alphabet, all endpoints, methods, grouping and stress-bank selection. The primary executor hashes a canonical record for every trace in enumeration order. A separate researcher independently implemented a symbolic calculation before reading the primary counts. It agreed on all 15 exact-match and wrong-cell totals, all observation-class ceilings, the three-way disagreement counts and stress-class sizes. Different independent stream encodings have different full-stream digests. [Primary enumerator](enumerate_study.py) · [Independent verifier](verify_independent.py) · [Independent counts](evidence/independent.json)

There are three jobs, three owners and exactly two later instructions. The formal requests specify their meaning in advance; no production calendar, scheduling authority, human distribution or deployed configuration was observed. Run the following from this directory using Python 3.9 or newer.

```sh
python3 -B enumerate_study.py replay
python3 -B verify_independent.py
sha256sum --quiet -c SHA256SUMS
```
