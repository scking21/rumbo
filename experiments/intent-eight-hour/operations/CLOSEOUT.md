# Closing the December 2 evidence window

The finalizer publishes two documents to the existing open draft [scking21/rumbo#86](https://github.com/scking21/rumbo/pull/86), on `codex/intent-eight-hour-dec02` against `main`. It runs once under a nonblocking owner lock, takes the shared publication lock only while verifying and writing the closeout, and ends by **17:53:57 UTC on December 2, 2026**. Its only remote write is a non-force push of the two new documents. The regular checkpoint publisher retains its own schedule. [Work window](../RUN.md) · [Checkpoint publisher](checkpoints.py)

## What appears on the draft

* `experiments/intent-eight-hour/FINAL.md` summarizes the published study reports and both workloads. The reader can trace each study excerpt to the immutable source commit. The report distinguishes source evidence, actual command time, synthetic benchmark time and intentionally idle time.
* `experiments/intent-eight-hour/final/closure.json` records the source head, main revision, timestamps, source paths/hashes, the verified publisher receipts, workload evidence and the GitHub check runs and commit-status contexts actually returned for those revisions. The closing commit adds these two paths exclusively. The final push uses a temporary private Git index with the exact remote branch tip as its sole parent.
* The resulting closeout commit cannot contain its own SHA or CI state. Scratch `closeout/receipt.json` holds its confirmed SHA, the verified draft head, main, both permanent links and their observed CI state. Near the cutoff the owner reads main and the draft again, writing `closeout/latest-ci.json`. A run with zero reported jobs is recorded as zero. A pending or unavailable status retains that state.

## Receipt and metric checks

The owner waits starting at 17:50:20 UTC for scratch `branch-publisher/1750.json`. It checks the publisher's commit, matching head, publication URL and observation time, verifies ancestry against the fetched research branch and compares the exact bytes of `hourly/1750.json` at the receipt commit and closing source head. The matching pressure audit and longitudinal progress must agree with that summary. GitHub must identify the exact repository, PR number, open draft state, base and head branch.

The pressure totals come from the latest published paired audit. It must report two real calls per completed pair. Training/measurement flags named `target_missing` in the historical raw audit also counted visible `--item` pointers. The final report derives whole-quote, target-pointer, target-absent, other-content and unreadable counts only from the corrected same-increment `display.json`, with the same completed-pair count and end-chain digest. Failure to find that corrected audit leaves those categories unavailable. The longitudinal summary keeps original histories and single-turn deletions distinct. A published final archive audit must match the progress totals and regenerated original count.

Beginning 17:53:29 UTC a missing final publisher receipt permits a partial closeout using the latest valid branch evidence only after the regular publisher releases its owner lock. The closeout reserves ten seconds for checking the remote result before starting any push. Rejected receipts retain their error in the closure. A separate published workload may be newer than the last verified combined checkpoint. If transport or concurrent activity prevents final readback, the owner records the last attempt and locally available publisher evidence in scratch. Any claim of verified remote publication requires `receipt.json`. The job emits no GitHub comments or chat messages.

## Rehearsal, startup and recovery

The code is [close_campaign.py](close_campaign.py). It requires Python 3, Git, the authenticated GitHub CLI and read access to the checkout's Git objects. Scratch uses one owner lock and an isolated bare object database, so publication cannot stage other lanes' uncommitted edits. The published reports are read from Git objects at a verified remote SHA.

Run the read-only rehearsal before the first hourly publication. It queries the actual draft and main refs and their CI, reads existing published reports and pilot workload data, renders an in-memory preview, requires the missing-final guard to hold, and uses temporary data to test receipt matching, corrected pressure categories, longitudinal totals and rejected checksums. It writes only a scratch rehearsal receipt. It creates no commit or closing documents.

```sh
study=/workspace/rumbo-eight-hour/experiments/intent-eight-hour
state=/workspace/scratch/rumbo-eight-hour/closeout
mkdir -p "$state"
python3 -B "$study/operations/close_campaign.py" rehearse
```

One owner can be started or resumed before the deadline. Use the immutable scratch copy whose SHA matches `armed.json`. If the published script is required for recovery, first compare the two hashes. The command below is for a fresh installation of the closeout owner.

```sh
study=/workspace/rumbo-eight-hour/experiments/intent-eight-hour
state=/workspace/scratch/rumbo-eight-hour/closeout
mkdir -p "$state"
cp "$study/operations/close_campaign.py" "$state/close_campaign.py"
nohup setsid python3 -B "$state/close_campaign.py" arm </dev/null >"$state/owner.log" 2>&1 &
```

Read `armed.json` for its actual PID, script digest and deadline. After a transport interruption the owner re-fetches the branch. If both final files already exist, it validates their contents, originating parent and exact two-file commit before writing the verified receipt. An existing scratch receipt also requires this remote verification after a restart. A changed draft or main is fetched and checked again. If either target identity or the deadline no longer permits a push, use the observed artifacts and failure receipt when reporting the partial outcome.
