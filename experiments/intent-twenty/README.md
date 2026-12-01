# Twenty experiments on carrying out a user's intent

This campaign tests whether a change in interpretation leads to the requested action or artifact under varied wording, state and competing choices. Each experiment has its own author, transparent baseline, candidate policy, case generator and exact outcome. The same public input goes to both policies. Each lane's report identifies its authorship and limits. A generated seed is a trial, and repeated wording or equivalent decisions can occur across seeds.

## Three-hour measurement

Twenty independent Python processes run on one shared host. Each worker repeatedly generates a new case and executes both policies. The supervisor requires at least 10,800 seconds of overlapping execution and 10,800 credited seconds for every lane in a single uninterrupted campaign attempt. Setup, sleep, breaks between attempts and time spent waiting for GitHub do not count. Process CPU time is reported separately from wall time on the shared machine. A checkpoint records start and end, CPU time, first seed, number of matched predictions, error categories, public-input diversity estimate and result digest. Checkpoint chains permit independent verification. Failed or interrupted attempts remain visible.

The three hours refer to the continuously executing experiments. The twenty research agents design and validate those experiments in waves under the session concurrency limit. Each lane uses deterministic policies unless its report explicitly states a measured model condition.

## Reproduction

The run commands and verified results are added with the campaign receipt. Research code and data are confined to this directory.
