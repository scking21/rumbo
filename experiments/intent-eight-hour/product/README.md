# Relationship warnings in decision lookup

The candidate adds a short review note to an existing `lookup --question` result when a stored quote supplies an explicitly competing detail. For a delivery-date question, “Pick up the crate on Friday” brings back the entire quote, its scope and its ID, with the note “The quote mentions pickup. Verify the requested delivery detail.” The change is available as a research patch against product commit `38acc5c`. [Frozen patch](candidate.patch) · [Source and build fingerprints](freeze.json)

The command still ranks the same records. It spends only unused space on the optional `review` field after rendering every complete quote, pointer and omission count. `lookup --item` returns the original complete item. A tight character budget can leave a warning out. The candidate and the prior research helper were each exercised through the source Claude helper and the unpacked Codex-local adapter. These subprocess measurements cover the helpers directly. [Public replay](benchmark/README.md)

## What changed on published questions

At the default 1,500-character limit, seven of the 92 published questions gained a warning. They are the seven failures named in PR 84's 28-case study, which informed the candidate design. None of the 46 cases keyed as answerable gained a warning. All ordered records, complete quotes, scopes, statuses and exact-ID reads matched the shipped helper after removing the optional field. The separate focused research reader went from 21/28 to 28/28 on those known cases when it treated a warning as a reason to seek review. It retained three unsupported reports on the earlier 40 cases. [Paired scores and limitations of each comparison](benchmark/README.md)

Five developer-authored probes after the freeze expose the boundary. “It will be on your doorstep by noon tomorrow” settled a delivery deadline and still drew a warning because the preceding sentence mentioned collection. “90 GB for a fiver a month” also drew an unnecessary warning. A quote about weighing an instrument on Thursday drew no warning for a calibration-date question. The lookup supplies possible evidence for a successor to read. [Exact returns and interpretations](limitations.json)

## Reproduce

Use Python 3.12 and Git from a local clone containing the pinned commit. The following commands reconstruct the two changed files in a temporary directory, verify both surfaces' archived results and repeat the counterexamples.

```sh
repo=$(git rev-parse --show-toplevel)
study="$repo/experiments/intent-eight-hour/product"
run=$(mktemp -d)
python -B "$study/prepare.py" --repo "$repo" --out "$run/frozen"
runtime="$run/frozen/rumbo/scripts/record.py"
python -B "$study/check_examples.py" --runtime "$runtime"
python -B "$study/benchmark/verify.py" "$study/benchmark/baseline"
python -B "$study/benchmark/verify.py" "$study/benchmark/candidate"
python -B -m unittest discover -s "$run/frozen/rumbo/tests" -p test_intent_lookup.py
```

For a fresh run of the 1,332 CLI invocations and 138,552 display-budget checks, continue in the same shell. The effective rank, row contents, original quote placement and responses for insufficient budgets are checked on all 92 public questions.

```sh
sha=051ed4b98f2b437143da0bd8dfeabdcf1adc917ec24b22b02c18ad4c12c532a7
python -B "$study/benchmark/replay.py" --repo "$repo" --stage baseline --out "$run/baseline"
python -B "$study/benchmark/replay.py" --repo "$repo" --stage candidate --candidate "$runtime" --sha "$sha" --baseline "$run/baseline" --out "$run/candidate"
python -B "$study/benchmark/verify.py" "$run/baseline"
python -B "$study/benchmark/verify.py" "$run/candidate"
cmp "$run/candidate/summary.json" "$study/benchmark/candidate/summary.json"
python -B "$study/benchmark/budget.py" --repo "$repo" --candidate "$runtime" --sha "$sha" > "$run/budgets.json"
cmp "$run/budgets.json" "$study/benchmark/candidate/budget-audit.json"
```

The candidate passed all 553 tests in the strict project suite with Chromium. The legacy adapter suite ran 612 tests, with one root-only file-ownership test skipped. The reconstructed frozen candidate passed all 16 lookup tests. [Product regression receipt](regressions.json)
