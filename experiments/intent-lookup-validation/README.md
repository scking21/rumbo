# Evidence available through the local record CLI

Following the item pointers returned by `lookup --question` recovered the complete source on both sides of **14/14 long permission reversals** at both budgets. The first view alone exposed the required permission clauses on **0/14**. Exact reads are unbounded and require extra calls. We measured CLI output on saved synthetic records. No person or agent interpreted the results or acted on them.

At 1,500 characters, the initial question lookup displayed 14/15 crowded records’ terminal targets. The missed case prompted a replacement-link change. On a repeat, the final implementation displayed 15/15 targets and 10/15 complete audit paths. The revised result for the renamed commission is a post-hoc regression check.

## First run of the integrated feature

The [initial per-case results](initial-results.json) came from commit `d33efb38c8aa180575bdf0970de71b3051adf206`. The SHA-256 of the tested `record.py` was `55813bdb294045899d59b674bd53103504bf1a84c2e83cf8a1eb075c787aad01`.

### Long permission reversals

All 28 sides came from an earlier, independently authored test set. Each target quote was roughly 2,800 characters long. Eight pairs required two separated clauses. Two explicitly inapplicable items contained the competing answers. The scorer required the source words to be attributable to the target ID.

| Character cap | Ordinary `show`, pairs with evidence | Question view alone | After opening every displayed pointer | Follow-up calls for 28 sides | Characters in those follow-ups |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 450 | 0/14 | 0/14 | 14/14 | 84 | 119,419 |
| 1,500 | 0/14 | 0/14 | 14/14 | 28 | 88,437 |

At 450 characters the first view returned three pointers per side. At 1,500 it included both decoy quotes and one pointer per side. At each cap the target ranked first on 17/28 sides, and 10/14 pairs with opposite outcomes produced identical first views. No target quote was clipped. As a separate control, supplying the target ID directly recovered the complete item on 28/28 sides. The ordinary handoff showed the target ID on 28/28 sides at each cap, so manual inspection of the saved record was also possible.

### Crowded records

Each of these 15 previously frozen records contains 60 items. The named terminal target sits in the interior. A complete audit path requires the full wording on every row cited by the fixture author, including rows used to rule out competing scopes or trace past decisions. Each cell gives **terminal targets / cases** and **complete audit paths / cases**.

| Group | Cap | Ordinary `show` | Question view alone | After opening every displayed pointer | Follow-up calls |
| --- | ---: | --- | --- | --- | ---: |
| Determinate | 450 | 0/12, 0/12 | 3/12, 0/12 | 9/12, 4/12 | 29 |
| Unresolved | 450 | 0/3, 0/3 | 2/3, 0/3 | 3/3, 0/3 | 6 |
| Determinate | 1,500 | 0/12, 0/12 | 11/12, 8/12 | 11/12, 8/12 | 10 |
| Unresolved | 1,500 | 0/3, 0/3 | 3/3, 2/3 | 3/3, 2/3 | 2 |

At 1,500 characters the obsolete commission name in h01 failed to retrieve the current die gap, even after following every displayed pointer. In h07 the question view showed the outbound consignment and the color lookup but omitted the intermediate cartridge-to-grade mapping. In h15 the withdrawal was visible, while its historical predecessor was outside the current-item search. Supplying each audit ID directly recovered 51/51 full items across the 15 cases. Exploring replacement links or asking another question could expose additional evidence. This evaluation followed the explicit pointers from the initial question only.

### Scope and absence controls

At both caps the question about publicly circulating a museum catalogue returned both full quotes, each paired with its own scope and status. One authorized internal circulation and the other reserved the public decision for the user. Both quotes also appeared in ordinary `show`. A question about lunar valve torque returned zero matching items at both caps. Requesting the nonexistent ID `MISSING` gave exit code 1 with empty standard output.

All 90 question views fit the requested cap including framing and the final newline. Ordinary `show` applies its budget before framing and omission notices. Exact reads agreed with the source for ID, status, scope, summary, full wording, reference and replacement metadata. All input files retained their original bytes. Source agreement measures fidelity to the saved record. It cannot establish that the record captured the user's words correctly.

## Post-hoc check of the replacement-link change

The initial h01 miss prompted a change to look up explicit replacement links when a question mentions a former name. We repeated the complete protocol with the same evaluator, fixtures, questions, caps and scoring rules. The revised h01 view put J72 first, displayed the full 0.95 mm instruction and named J51 as the historical match. The full audit also calls for the words in J51 and the intervening item J04. Those historical quotes still required additional investigation.

| All 15 crowded cases | 450, initial → revised | 1,500, initial → revised |
| --- | ---: | ---: |
| Terminal quote in question view | 5 → 6 | 14 → 15 |
| Terminal quote after following displayed pointers | 12 → 13 | 14 → 15 |
| Full audit in question view | 0 → 0 | 10 → 10 |
| Full audit after following displayed pointers | 4 → 4 | 10 → 10 |

The other 88 question views were byte-identical across the two runs. At 450 characters, h02 and h05 still missed the terminal item after every displayed pointer was opened. At 1,500, h01, h02, h03, h07 and h15 still lacked at least one audited quote. Generalization of the former-name change would require fresh cases. The final tested `record.py` SHA-256 was `1211799766167ee6c9950c248dd299b1f3c03b44635572d79bae107776a54529`. [Final per-case results](results.json)

## Reproduce

From the repository root, run the following command using Python 3.9 or later.

```sh
python3 experiments/intent-lookup-validation/evaluate.py --out /tmp/lookup-results.json
```

For the first run, use the same evaluator with the earlier CLI and fixtures in a temporary directory.

```sh
replay_dir=$(mktemp -d)
git archive d33efb38c8aa180575bdf0970de71b3051adf206 rumbo/scripts/record.py experiments/intent-recovery-5 | tar -x -C "$replay_dir"
mkdir -p "$replay_dir/experiments/intent-lookup-validation"
cp experiments/intent-lookup-validation/{evaluate.py,PROTOCOL.md} "$replay_dir/experiments/intent-lookup-validation/"
python3 "$replay_dir/experiments/intent-lookup-validation/evaluate.py" --out "$replay_dir/initial.json"
cmp "$replay_dir/initial.json" experiments/intent-lookup-validation/initial-results.json
```

The runner verifies both frozen fixture hashes, reuses a temporary file for the synthetic records, and invokes the source CLI as a subprocess. It opens every displayed pointer before grading the returned IDs against the fixture. Oracle reads use IDs taken directly from the fixture and have a separate score. The results include per-case displayed IDs in rank order, pointer calls, evidence coverage, view hashes, and the implementation hash. [Protocol](PROTOCOL.md) · [Results](results.json) · [Runner](evaluate.py)

## Former titles with competing question words

Ten additional synthetic pairs ask for a project by its former name. Each pair swaps the historical labels between an authorized and a rejected decision. Both current quotes, both scopes and all other question words stay fixed. One historical row and an unrelated draft repeat the administrative terms in the question. A pair scores on first rank only when the CLI puts the correct successor first on both sides.

| Question cap | First-ranked targets, baseline → candidate | Both sides ranked first | Target recoverable after opening displayed pointers |
| ---: | ---: | ---: | ---: |
| 190 | 10/20 → 18/20 | 0/10 → 8/10 | 11/20 → 18/20 |
| 1,500 | 10/20 → 18/20 | 0/10 → 8/10 | 20/20 → 20/20 |

At 190 characters every displayed item required an exact read. At 1,500 characters both versions displayed all target quotes. Two first-rank misses remained on the rejected side. In `loose_suffix`, the unquoted name in “previously called Argent Gate last season” runs into a time description. In `embedded`, “Silver Bay” occurs inside a longer stored summary. The check measures ordering and evidence availability on authored examples. It does not measure reader decisions.

From the repository root, replay both versions with Python 3.9 or later.

```sh
baseline_dir=$(mktemp -d)
git show 33e4da4068c4a71cf58c879240cd188bbf48e7ea:rumbo/scripts/record.py > "$baseline_dir/record.py"
python3 experiments/intent-lookup-validation/former_titles.py \
  --baseline "$baseline_dir/record.py" --candidate rumbo/scripts/record.py
```
