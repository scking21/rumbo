# Replay the broad local check

Use a local Rumbo clone containing `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. The supplied patch is the exact second revision from the sealed source-lookup study. The runner uses two separate checkouts. It saves a combined stdout and stderr log per suite, physical start and end times, exit status, the command, suite counts and any cutoff.

The environment used Python 3.12.14, Playwright 1.62.0, Authlib 1.8.0, Requests 2.34.2, PyJWT 2.15.1, cryptography 50.0.0, jsonschema 4.26.0, wheel 0.48.0 and setuptools 84.2.1. It used the installed `/usr/bin/chromium` and Node v24.22.3. The CI workflow lists setuptools 84.0.0 and normally installs a matching Playwright browser. The local environment used its preinstalled dependencies and did not resolve packages from a registry. [Environment receipt](environment.json)

From this folder, set `RUMBO_LOCAL_CLONE` to the authorized local clone and `RUMBO_TEST_PYTHON` to a Python interpreter with the test dependencies. On Linux with Chromium at the recorded location, create new temporary checkouts and run the same bounded local lanes.

```sh
export RUMBO_CHECK_DIR="$(mktemp -d)"
mkdir -p "$RUMBO_CHECK_DIR/checkouts" "$RUMBO_CHECK_DIR/evidence"
git clone -q --shared --no-checkout "$RUMBO_LOCAL_CLONE" "$RUMBO_CHECK_DIR/checkouts/base"
git clone -q --shared --no-checkout "$RUMBO_LOCAL_CLONE" "$RUMBO_CHECK_DIR/checkouts/v2"
git -C "$RUMBO_CHECK_DIR/checkouts/base" checkout -q --detach 33e4da4068c4a71cf58c879240cd188bbf48e7ea
git -C "$RUMBO_CHECK_DIR/checkouts/v2" checkout -q --detach 33e4da4068c4a71cf58c879240cd188bbf48e7ea
git -C "$RUMBO_CHECK_DIR/checkouts/v2" apply --check "$PWD/candidate.patch"
git -C "$RUMBO_CHECK_DIR/checkouts/v2" apply "$PWD/candidate.patch"
python3 -B run.py --checkouts "$RUMBO_CHECK_DIR/checkouts" --python "$RUMBO_TEST_PYTHON" --out "$RUMBO_CHECK_DIR/evidence" --minutes 11.75
```

`run.py` sets nice +6 and runs at most two lanes, one per checkout. Its per-suite maximum walls are 510 seconds for strict, 450 for the preserved adapter, 210 for the offline wheel, 40 for compilation and 20 for whitespace. The common wall limit is 11 minutes 45 seconds. The runner sends SIGTERM to the subprocess group at timeout and SIGKILL after a four-second grace period if necessary. Runtime depends on concurrent host load. The full local CI section also runs on other Python versions and operating systems in separate CI jobs. Deployment smoke, the separate Sites workflow, package install steps and artifact uploads were outside this local check.

To verify the supplied logs offline, run the following commands from this folder. The second command exits with 0 for finalized, internally consistent receipts, including an explicitly timed-out suite. Consult the receipt for actual pass or failure status.

```sh
sha256sum -c SHA256SUMS
python3 -B verify_receipt.py
```

The additional finite core comparison reuses the prepared checkouts and interpreter. Launch it after the main lanes start to reproduce the deliberately overlapping campaign load. Execution order and per-module time caps are recorded in the script and receipts.

```sh
python3 -B core_matrix.py --checkouts "$RUMBO_CHECK_DIR/checkouts" --python "$RUMBO_TEST_PYTHON" --out "$RUMBO_CHECK_DIR/evidence" --minutes 7
python3 -B verify_core.py
```

Separate compile and whitespace checks followed the CI commands on both trees. Their command lines, exit codes and output are retained in [mechanical.json](mechanical.json).

After the core selection completed, its free supplemental lane attempted the CI offline wheel command on each tree at nice +8 for up to 70 seconds per checkout. Both builds use local dependencies and the wheel script's explicit `--no-index` options.

```sh
python3 -B wheel_probe.py --checkouts "$RUMBO_CHECK_DIR/checkouts" --python "$RUMBO_TEST_PYTHON" --out "$RUMBO_CHECK_DIR/evidence" --seconds 140
```
