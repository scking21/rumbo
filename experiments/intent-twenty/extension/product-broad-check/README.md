# Broad local verification of the frozen source-lookup patch

The finite CI core selection completed 216 tests on pinned main and 216 on the same revision with the exact source-lookup patch. 11/11 base modules and 11/11 patched modules passed. The table distinguishes completed unittest suites from partial logs. Only completed suites with exit code 0 establish a passing suite. [Machine-readable receipt](receipt.json)

| Local verification | Pinned main | Main with frozen V2 |
| --- | --- | --- |
| Full strict project suite, with real Chromium | Timed out after 510.1s, 248 visible completions, 0 failures, 0 errors, 0 skips | Timed out after 510.1s, 248 visible completions, 0 failures, 0 errors, 0 skips |
| Preserved Claude adapter suite | Timed out after 195.0s, 155 visible completions, 2 failures, 0 errors, 0 skips | Timed out after 194.9s, 155 visible completions, 2 failures, 0 errors, 0 skips |
| Installed wheel, offline | Outside time budget | Outside time budget |
| Offline wheel (supplementary lane) | Timed out after 70.0s | Timed out after 70.0s |
| Compile and whitespace checks (supplementary run) | Both passed | Both passed |
| CI's 11-file standard-library core selection on Python 3.12.14 | 11/11 modules passed, 216 tests in completed modules, 0 visible skips | 11/11 modules passed, 216 tests in completed modules, 0 visible skips |

Each tree began at `33e4da4068c4a71cf58c879240cd188bbf48e7ea`. The second tree received the two-file patch with SHA-256 `b0c00759599406daf16d2b0148496ad50e516d3545aaf51d83d0e5f5fc1119a8`. Both source files still matched their pre-run digests afterward. The originally published lookup study and its manifests were left intact. [Patch](candidate.patch) · [Environment](environment.json)

The two observed adapter failures shared the same test IDs on both trees. One was `FalseAlarmTests.test_long_messages_stay_fast`. The other was `GateScaleTests.test_a_large_record_in_a_long_session_stays_well_inside_the_hook_timeout`. Both measure elapsed time under a wall-clock threshold. The interrupted suite did not emit its final traceback summary. In a separate two-test rerun, the base exceeded the two-second guard on two subcases (2.82s and 2.32s) and the three-second hook guard (4.36s). V2 exceeded the two-second guard on one subcase (3.38s) and passed the hook guard on rerun. These are load-sensitive observations. Neither timing regression was unique to V2 in the broad run. [Rerun commands and statuses](timing_replay.json) · [Base timing log](logs/replay-base-timing.log) · [V2 timing log](logs/replay-v2-timing.log)

The main lanes started together at 22:35:22 UTC on December 1, 2026 at nice +6 during a concurrent research campaign. Each had a common 11 minute 45 second wall limit. The strict entry point follows the repository's ordinary full-verification CI command. Six real-Chromium browser tests visibly passed in each partial strict run. Its environment also provided the optional authentication packages. System Chromium and a slightly newer setuptools were used. CI's external install and artifact-upload steps, separate deployment smoke, Sites jobs and additional OS/Python versions were omitted. [Exact commands and start/end times on base](base.json) · [Patched lane](v2.json)

A low-priority supplemental lane also attempted the same offline wheel command after the core selection finished. Its 140-second wall was split evenly between checkouts. This was isolated from the main lane scheduling order. [Wheel probe results](wheel_probe.json)

The supplementary core comparison used the 11 filenames in CI's Python 3.9 core job and the available Python 3.12.14 interpreter. Each ordinary unittest file command ran at nice +8 in a single lane, alternating the order of the two trees. Its independent seven-minute budget bounds this evidence. These tests overlap the full strict suite. Counts from different runners should be read separately. [Per-module receipts](core_matrix.json) · [Independent core comparison](core-comparison.json)

Use the main comparison for maximum summarized test counts, physically visible completed test IDs, fail/error/skip IDs and per-log SHA-256. Some unittest descriptions span multiple output lines, so the supplementary raw single-line count can be smaller than the independent visible-completions count. The difference between the two partial counts across trees reflects progress at the wall limit. The retained files include every emitted failure traceback. [Independent main comparison](comparison.json) · [Raw logs](logs/) · [Replay and offline verification](REPLAY.md)
