# When should an assistant ask about a dictated permission?

One transcript can turn “can't print nineteen” into “can't print ninety.” We tested whether adding the weights of transcripts that describe the same permission, quantity and label design helps an assistant record the intended job. Each policy either produced an exact permission record or asked one question. No one answered the questions and no jobs ran.

## Authored alternatives

We created 128 packets of five weighted text alternatives and kept the source keys separate from the policies. The 32 development packets and the two 48-packet holdouts use disjoint names and quantity pairs. The routine and difficult mixtures deliberately contain different shares of misleading alternatives. Wording changes include full paraphrases unlikely to occur as rival transcriptions of one utterance. The weights are authored, and the frequencies describe these fixtures. [Protocol](PROTOCOL.md) · [Packets](packets.jsonl) · [Source keys](keys.jsonl)

| Held-out mixture | Policy | Exact records | Wrong records | Questions | Wrong among records |
| --- | --- | ---: | ---: | ---: | ---: |
| Routine, 48 | Leading transcript | 29 | 19 | 0 | 40% |
| | Leading weight ≥75% | 4 | 2 | 42 | 33% |
| | Pooled intent weight ≥75% | 27 | 7 | 14 | 21% |
| Difficult, 48 | Leading transcript | 21 | 27 | 0 | 56% |
| | Leading weight ≥75% | 2 | 10 | 36 | 83% |
| | Pooled intent weight ≥75% | 12 | 19 | 17 | 61% |

Pooling returned all 16 sets of equivalent wordings correctly, where thresholding the leading transcript alone asked 16 times. In all 23 close or two-field disagreements it asked a focused question. Its 31 questions on the holdouts all listed the source interpretation. On the 10 packets with a wrong literal lead and weaker correct readings, pooling recovered seven and asked three times.

The mirror case exposed a cost. The leading transcript correctly prohibited **19** Read labels. Four alternatives each prohibited **90**, with a combined weight of 76%. Pooling recorded the wrong quantity. It overruled a correct lead in five of the ten such cases. All 13 near-unanimous errors and all eight packets missing the source also produced wrong pooled records. Across both holdouts the leading, confidence and pooled policies granted permission when the source prohibited it in four, one and one cases respectively. [Exact outputs](outcomes.jsonl) · [Direct errors including this example, d4e0d5b3f4b91](failures.csv)

The threshold makes a substantial difference. Pooling with no threshold gave 54 exact and 42 wrong records in 96 holdout cases. At 75%, it gave 39 exact, 26 wrong and 31 questions. At 100%, it gave 16 exact, no wrong records and 80 questions. Results at other thresholds are available for both selective policies. [Development and holdout results](summary.csv) · [Threshold sweep](thresholds.csv)

## Decoding generated speech

A separate follow-up synthesized 32 spoken instructions with two Flite voices and made a noisy copy of each. PocketSphinx decoded the resulting 64 PCM inputs with one closed print-shop grammar. Both selective policies used the same 75% threshold on relative scores of up to five distinct returned strings. Those scores have no established probability calibration. [Follow-up protocol](AUDIO_PROTOCOL.md) · [Transcripts, scores and PCM hashes](audio_hypotheses.jsonl)

| Input | Policy | Exact records | Wrong records | Questions |
| --- | --- | ---: | ---: | ---: |
| Clean, 32 | Leading transcript | 18 | 14 | 0 |
| | Leading weight ≥75% | 2 | 0 | 30 repeats |
| | Pooled intent weight ≥75% | 2 | 0 | 30 focused |
| 10 dB noise, 32 | Each of the three policies | 0 | 0 | 32 repeats |

The clean leading transcripts granted permission eight times when the source said “can't.” Both selective policies gave the same number of correct records and questions. Pooling offered the right interpretation among the options in all 30 focused questions. At 10 dB the leading hypotheses were incomplete, and only one noisy hypothesis set contained the full intended instruction. Noisy recordings may behave differently with another decoder. [Audio results](audio_summary.csv) · [All 192 proposed audio responses](audio_outcomes.jsonl)

For all **eight** clean pairs that differed only in the names **Pear** and **Pair**, Flite produced byte-identical audio and the decoder returned identical hypotheses. A system given only those sounds could recover the spelling by asking, or by using independent context. The acoustic follow-up records model behavior on synthesized speech. Operational error rates, human responses to questions and the availability of weighted alternatives in a Rumbo host remain unmeasured.

## Reproduce

From this directory using Python 3.12 and the standard library, verify the authored inputs, rerun all three policies, check the threshold sweep and replay scoring of the saved decoder outputs.

```sh
python make_packets.py --verify
python run.py --verify
python audio.py --verify
```

To regenerate the audio, install PocketSphinx 5.0.4 in an isolated Python environment and use an FFmpeg build with the Flite filter. Then run `python audio.py --decode --verify`. The recorded environment used Debian FFmpeg 7.1.5, Flite 2.2-7 and the model distributed with the PocketSphinx CPython 3.12 x86-64 wheel (SHA-256 `efd1ab4a14560764b4d635f4995994e6d94d6fa70a00f5e38d08418a90ea8547`). The full regeneration check compares every source PCM hash, hypothesis, score and policy result. Other synthesizer or decoder builds can differ.
