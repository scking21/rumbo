# Transfer to 16 newly written situations

On 32 new questions, the reader correctly sent **10/16 unsupported requests** for verification and kept **14/16 supported answers**. The frozen lookup warning caught **1/16** and kept **15/16**. The reader gained 10 decisions over the warning and lost two, for **24/32 vs 16/32** correct. The lookup returned the intended full quote on all 32 inputs. An optional warning and a model's no-answer prediction are different interfaces exposed here through a common support decision. [Frozen design](../TRANSFER.md) · [Per-question outputs before scoring](https://github.com/scking21/rumbo/blob/ac4ca483fc03cf9c23dd381b3ac843569f2098b4/experiments/intent-eight-hour/answerability/transfer/first.json) · [Paired counts](summary.json)

| Question form | Reader recognizes unsupported | Reader retains supported | Lookup recognizes unsupported | Lookup retains supported |
|---|---:|---:|---:|---:|
| Yes/no beginning with an auxiliary | 4/8 | 6/8 | 0/8 | 8/8 |
| Open detail question | 6/8 | 8/8 | 1/8 | 7/8 |

The show manager described two bell taps at the opening and mentioned a closing signal without specifying the number of taps. Both approaches treated the closing question as answerable; the model pointed to “two.” On the 16 paired situations, the model classified both questions correctly in eight. It recovered just one in each of the other eight. [Public cases](public.jsonl) · [Author's key and rationale](key.jsonl)

A second reader saw only the public quotes and questions. It agreed with the author on 31/32 and disputed one permission question. The described grant applied to posed portraits in June. The question about candid shots in September could ask about that particular grant, for which “no” is supported, or about any permission the editor may have had. Removing the disputed case gives 23/31 vs 16/31 correct. Giving it the opposite label gives 23/32 vs 17/32. These 16 synthetic situations were written by one author. The study measures a decision to verify or answer; it does not establish whether a generated final answer is correct. [Independent judgments](auditor.jsonl) · [Sensitivity to the disputed label](audit.json)

The study published both bank hashes before inference, and published the first predictions before opening the answer key. A separately initialized model and 32 repeated CLI calls reproduced the entire first-predictions file byte for byte. [Bank seal](https://github.com/scking21/rumbo/commit/2a24a02741702f46ada33dae0e5ebaf87ed2b582)

From the parent directory, after following its cache setup, reproduce the buffer and scores using new output paths.

```sh
python -B transfer.py forecast --public transfer/public.jsonl --cache /tmp/rumbo-answerability-inputs --out /tmp/rumbo-fresh-first.json
python -B transfer.py score --first /tmp/rumbo-fresh-first.json --key transfer/key.jsonl --out /tmp/rumbo-fresh-score.json
python -B transfer/audit.py
```
