# Checking a generated summary against the conversation

Four fresh readers audited 32 sentences from 32 public conversations. Each sentence was assigned to one reader who saw two retrieved turns and a different reader who saw the complete dialogue. All 64 first judgments were sealed before scoring against the human annotations. [Protocol](PROTOCOL.md) · [First judgments](first/) · [All paired results](results.json)

| Method | Correct of 32 | Detected of 11 labeled errors | False flags among 21 supported sentences |
|---|---:|---:|---:|
| Two retrieved turns | 28 | 10 | 3 |
| Full dialogue | 29 | 9 | 1 |
| Full dialogue upon request | 29 | 9 | 1 |
| Lexical overlap, threshold set on 27 other dialogues | 20 | 10 | 11 |
| Accept every summary | 21 | 0 | 0 |
| Flag every summary | 11 | 11 | 21 |

The lexical baseline uses the maximum single-turn cosine similarity. The two-turn reader receives the two highest-ranked turns in conversation order.

The two-turn reader requested full review on **9/32** cases. Substituting the independent full-dialogue decision fixed two false alarms and introduced one missed error. It reproduced the full-dialogue verdict on every sentence. The selective policy processed 5.44 turns per sentence on average if it paid for both passes, compared with 12.00 for full review. The average number of distinct turns available under selective review was 4.88. We simulated the switch from recorded judgments. These counts do not measure latency or tokens.

One regression speaks directly to intent. A speaker gave a tentative prediction about what she would wear. The generated summary turned it into a personal preference. The two-turn reader flagged the wording and requested review. The full-dialogue reader approved it. On a different sentence, both readers accepted an inferred event type despite the source establishing only that one person was late and another would wait. Those are cases v10 and v31 in the [paired results](results.json).

The sample contains English, short conversations and one model-generated sentence per dialogue. Human label conventions matter. For example, the reference accepted a prediction about a future job that both readers flagged. Each presentation received one model judgment. Reader identity and view can both affect individual disagreements. Prior model exposure to these public materials is unknown.

## Replay

Download the pinned annotations and run the verifier in this directory. It checks the upstream digest, regenerates the exact sample and four packet digests, checks the sealed first responses, fits the lexical baseline on disjoint dialogues, and compares every result.

```sh
curl -fsSL https://raw.githubusercontent.com/731935354/Dia-Sum-Fact/fdec07df7ed239360c1f7d4b69f67c5289a335d0/annotations.json -o /tmp/rumbo-diasumfact.json
python3 -B score.py /tmp/rumbo-diasumfact.json --verify
```

The archive contains identifiers, numerical results and judgments. Retrieve the original text from its upstream source. [DiaSumFact paper](https://aclanthology.org/2023.acl-long.377/) · [Pinned dataset](https://github.com/731935354/Dia-Sum-Fact/tree/fdec07df7ed239360c1f7d4b69f67c5289a335d0)
