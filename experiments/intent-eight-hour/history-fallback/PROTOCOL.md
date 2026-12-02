# When should older words fill a missing decision?

The first 707 cases of the continuous study suggested that six turns can recover retained values and can also obscure a user's correction. This follow-up tests a fixed rule on a different split of the same public simulator. Its results measure a frozen extractive reader's string accuracy on annotated dialogue states. Repeated appearances of a value are evidence available to the reader, not proof of user authorization.

Use the pinned train shards from the continuous-state frame, distinct from the exploratory test prefix. Select up to 40 turns per state category, one field per distinct dialogue across the full cohort. Within each category, rank the frame's existing units by SHA-256 of "fallback-heldout-v1|" plus the unit ID. Cycle through cleared, replaced, retained, absent and introduced until each reaches 40 or exhausts its pool. Skip previously selected dialogues. Labels enter sampling and scoring only. Retain every chosen case.

Always ask the same RoBERTa reader about the same field using each of three fixed views from the continuous-state protocol. These are the latest exchange, the last six turns, and user turns within that window. A positive original margin yields a candidate span. Otherwise the reader abstains. Predict with the following rules.

* The two baselines always use either the latest exchange or the six-turn output.
* The unrestricted fallback uses the latest exchange when answered and otherwise uses the six-turn output.
* The attribution-only fallback accepts the six-turn fallback only when its answer span lies entirely inside one user utterance, excluding the role prefix.
* The primary rule additionally requires the user-only view to give the same nonempty normalized answer. Abstain when the checks fail.
* A matched-volume control accepts an equal number of unrestricted fallback candidates selected by a fixed hash of "fallback-control-v1|" plus the unit ID, independent of correctness. Its acceptance budget is an after-run diagnostic.

Score exact match against the registered state aliases or abstention for an absent value. Report incorrect concrete answers, exact matches, missed known values, distinct model calls, scope of fallback and paired wins/losses. Report each category alongside pooled results. Define success as more exact matches than latest-exchange alone with no increase in incorrect concrete answers. Compare primary against attribution-only, unrestricted fallback and the volume control even if the endpoint fails. Preserve per-case input hashes, span offsets, margins, decisions and outcomes. Replay every policy from the raw records and rerun 5 cases selected by a fixed smallest hash per category. Never credit work in this parallel lane as additional campaign wall time.
