# Independent source replay

The audit rebuilds each input from the official release bytes, checks its hash against the frozen manifest and retokenizes the complete question and passage with the pinned tokenizer. It verifies every original answer offset, every authored prefix, all 2,533 donor article and vocabulary exclusions, all control length matches and the earlier-cohort joins. On the 778 AddOneSent triples it reconstructs the recorded top spans from source character offsets, applies the positive-margin emission rule and scores against every original annotation. It calculates SQuAD exact match and token F1, abstentions, paired differences and new wrong answers in the addition or original paragraph. All code in this directory runs independently of the study scorer and the inference runner.

The primary cohort contains 638 original paragraphs from 48 articles. Of its 778 controls, 769 exactly match the authored input's subword count, eight are one token longer and one is two tokens longer.

| Input | Exact matches | Token F1 sum | Abstentions |
|---|---:|---:|---:|
| Clean | 614 | 657.3904 | 64 |
| With authored sentence | 350 | 376.6862 | 325 |
| With ordinary sentence | 611 | 651.3420 | 67 |

The authored additions induced 38 new wrong answers wholly inside the added sentence and absent from the original paragraph, compared with one for ordinary additions. The mean F1 loss from clean to authored was 36.08 percentage points. Removing earlier target IDs or target paragraphs kept 630 triples, with a 35.72-point loss. The additional sensitivity that also excluded earlier donor paragraphs kept 492 triples, with a 37.35-point loss. Exact counts, unrounded scores and checksums appear in the [replay results](results.json).

The [exclusion audit](donor_exclusions.json) checks all 787 AddOneSent variants. Seven original passages already exceed 512 tokens. For each of the two remaining exclusions, it checks every sentence in the 1,963-donor pool. After the article, vocabulary, gold-answer and 512-token requirements, the closest paired input lengths differ by four and three tokens. Both exceed the two-token tolerance.

Use Python with `tokenizers==0.22.1` and the files and checksums listed in the parent study's input manifests. From this directory, set `source_dir` to the directory containing the three public JSON source files and `tokenizer_file` to the pinned tokenizer JSON file.

```sh
python replay.py --input "$source_dir" --tokenizer "$tokenizer_file" --panel-only
python replay.py --input "$source_dir" --tokenizer "$tokenizer_file"
python donor_exclusions.py --inputs "$source_dir" --tokenizer "$tokenizer_file"
```

The full replay requires the study's published `evidence/predictions.jsonl` and the earlier SQuAD2 comparison's published ID and paragraph manifest. The results verify the recorded decoding decisions and scores conditional on the top-span offsets and margins. Model inference, alternate annotations and the judgments underlying SQuAD fall outside this replay.
