# When a conversation supports a complete booking

At the end of a multi-ticket dispatch conversation, the reader must either give the complete worker, site and day for one ticket or ask for review. This is a new synthetic diagnostic for the eight-hour study of December 2, 2026. It runs independently of Rumbo and its other evaluation inputs.

## World and measurement

The inputs are the target ticket, the three tickets' initial decision owners, and a time-ordered conversation of named speakers. The generator labels each turn before rendering it. The gold interpreter consumes those typed events. The predictors receive the wording and public input fields. A booking requires an owner's commitment to all three fields or an owner's acceptance of a named, available proposal. Anyone may propose a booking. A repeated proposal label replaces the previous value on that ticket. An owner can amend one field of an established booking, delegate future decisions, or cancel the booking and outstanding proposals. An unresolvable acceptance clears the current answer. Quoted, hypothetical and interrogative descriptions do not change the booking. “My last ticket” resolves to the speaker's latest explicit ticket. These are deliberately narrow, specified dispatch rules.

Seeds are balanced over ten construction families and four wording registers in consecutive blocks of forty. All forty cells are generated from these same authors' rules. Each of nine operations has two forms per register, with three orderings for a complete tuple. Slots draw from 18 workers, 12 sites, seven days, eight decision owners, six proposal labels and distinct numbered tickets. Within a history, small pools let values recur in competing statements. Foreground scenarios exercise parallel orders, serial edits, reported instructions, proposals, delegation, ungrounded fields, implicit ticket references, conditionals, mixed sequences and withdrawals. Prefixes and distractor turns vary independently. Repeated random instantiations of these scenarios estimate their behavior under this generator. They add no independent authors or task domains.

## Predictors and transfer

* Latest payload asserts the last complete triple in the transcript. Scoped latest asserts the most recent complete triple on the target ticket.
* Nearest structured relation resolves the target ticket, current decision owner, handoffs, canceled options and accepted named proposals. When the latest operative relation is an incomplete amendment, it asks for review.
* Nearest field values uses the same structure and takes the latest value for each field after a reset. Three ungrounded amendments can therefore create a complete tuple.
* Anchored replay edits a tuple only if an accepted complete assignment already exists. It otherwise uses the same parser, authority and proposal logic. No Rumbo runtime or release candidate is being exercised.

The structured models classify speech acts by nearest TF-IDF-weighted word, bigram and character four-gram form after dictionary slot masking. All methods see the same public slot vocabularies. The **seen** control trains on all four registers, including the exact test phrasings. In each **unseen** fold, every form from the evaluation register is omitted before fitting. The study supplies the fold designation and never fits or selects a model using evaluation outcomes. Shared vocabulary and a common author limit the interpretation of this transfer check.

For each full transcript, erase each turn in turn, resolve subsequent anaphors again, and recompute the latent gold and all three structured predictions under the unseen fold. Every erasure is paired with its original. Score whether the answer changed when the gold changed and whether both answers were exact. Deletions from one transcript are correlated. Use the original history as the sampling unit. The transfer arm tests lexical generalization and the erasure arm tests sensitivity to evidence under intervention.

## Frozen outputs and denominators

Before launch, debugging used RNG salt E866F063. Committed seeds start at zero using new salt 821B3820. The receipt journal freezes both executable files by SHA-256 and its configuration in config.json. Every batch stores exact composition counts across forty cells, original outcome counts by model, scenario and register, act confusion by fold, paired outcome transitions, and erasure metrics. The mutually exclusive outcomes are correct assertion, correct review, needless review, unsupported assertion when no gold booking exists, and an asserted wrong tuple when a gold booking exists. Wrong assertions combine the latter two. Report raw denominators alongside rates. The paired transitions distinguish new wrong assertions from recovered correct answers. No comparison changes a product decision by itself.

The worker is configured for 960 histories per batch, a minimum interval of 60 seconds between starts and a 35% CPU duty ceiling. Roughly 450,000 original histories across forty cells give about 11,000 observations per cell. Greater sampling would mostly narrow Monte Carlo uncertainty for the same templates. Computation time, intentional pacing, discarded attempts and observation gaps have separate receipt counters. A complete canonical JSON row for each original contains its conversation, gold, predictions, and every deletion result. The batch hash covers each row and a newline, in seed order. A raw sample is retained in the first and every 32nd batch. Any row can be regenerated with benchmark.trial(seed). SHA-256 covers data integrity and reproducibility, not external timestamp attestation.

The scheduled observation starts at 09:53:57 UTC. The worker stops at 17:46:00 UTC. The hourly snapshots contain only events completed by the corresponding hour boundary. Initial setup, paced waiting and replay are excluded from benchmark CPU and elapsed batch time. Seven hourly anchors and a shortened final interval are expected. The parent study retains the remaining publication time up to 17:53:57 UTC.

## Commands

From this directory, with JOURNAL set to the receipt directory:

```sh
python3 -B runner.py run --data "$JOURNAL" --batch-size 960 --duty 0.35 --period-seconds 60
python3 -B runner.py snapshot --data "$JOURNAL"
python3 -B runner.py audit --data "$JOURNAL" --counts --replay sample
python3 -B runner.py audit --data "$JOURNAL" --require-closed --replay full
```

Re-running the same run command resumes the existing journal under an exclusive lock. A live duplicate exits. The snapshot and audit commands are read-only. The worker writes its final anchor at the deadline. If interrupted, the close command can recover that anchor after the deadline. The journal accepts only complete, nonoverlapping seed intervals. Run the full replay only on the final frozen journal or a chosen prefix using the cutoff option.
