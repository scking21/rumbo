# Replaying the selective-quote study

Use Python 3.11 or newer and the standard library. Extract the ZIP into an empty directory. Run the following commands from that directory.

```sh
sha256sum -c MANIFEST.sha256
python3 -B replay_all.py
```

The replay checks candidate, source, registration and closure hashes. It reconstructs the delivered text and its UTF-8 byte counts, audits reader chronology, rebuilds dispatch or clarification and independent posting receipts, reruns frozen scoring in a temporary directory and compares the results byte for byte. It generates no reader predictions.

For a second check, use a Git clone containing Rumbo commit `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. The checkout can point to any commit.

```sh
python3 -B replay_all.py --repo /path/to/rumbo
```

Full replay extracts the pinned Git tree into temporary storage, builds the genuine local Codex package, runs the Claude compact hook and Codex show entry point, reruns each adapter's exact-item lookup on every source row, applies the frozen research renderer and verifies every rendered artifact. Exact source escape sequences and final newlines are significant.

The `rendered` directory carries frozen public work orders, complete source records, original author keys, both genuine baselines, both candidate views and every authentic exact-lookup response. The service served the adapter's captured lookup payload on each actual native reader request. The `evidence` directory contains raw event and reader receipts, the committed local operations and the machine-readable scores. `freeze.json` records the pre-holdout candidate version. `registration.json` identifies the complete pre-reader material. `closure.json` seals the finished events and results. `development.py` used the prior cue study as development material. Its inputs are unnecessary for replay, and its frozen results are in `dev-smoke.json`. Raw reader hidden reasoning is unavailable. The simulator executed only synthetic work orders.

The standardized secondary cohort lives under `stress/`. Its pre-exposure registration and load generator are `stress/pressure-freeze.json` and `stress/pressure.py`. The top-level replay also rebuilds all sixteen background items, checks their insertion across all twelve unchanged work orders, verifies the author's original 36 files, and checks the independent reference audit.
