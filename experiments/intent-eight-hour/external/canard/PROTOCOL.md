# Which standalone rewrite matches the earlier conversation?

Registered before examining a test question, rewrite or history string, computing test collision counts, or tuning a model. The source paper, archive README, archive member list, schema keys/row counts and one training row with the rewrite withheld were inspected. The University of Maryland archive SHA-256 is ec5fa4c580b5b3759401d691d6035fdc5caf5c481d4a735410e86b8664288110. The README licenses CANARD under CC BY-SA 4.0.

## Study frame and hard negatives

Use the official test split. Each unit is one conversation. Make disjoint pairs of conversations in which a user asked the same normalized question, at least one earlier question-answer pair exists on each side, the conversation topics (Wikipedia article titles) differ, and the two human standalone rewrites differ. The current question is lowercased, punctuation removed, word order retained, and curly apostrophes normalized. Pairing uses source IDs and turn numbers only after testing those eligibility conditions. Enumerate all eligible edges, hash their two sorted source keys with the prefix "CANARD-pairs-20261202", and greedily select edges in that order while neither conversation is used. Report the whole resulting frame, counts and its limitations. The gold rewrite is the human rewrite attached to each original dialogue. Both members of a pair face the same two genuine human options. Give the two options the same hash-defined order on both sides. Ties choose the earlier option. A deterministic current-question-only reader consequently has exactly 50% accuracy. Different wording can still be a valid rewrite of the same request. This is a closed-set source identification task.

Represent each option and source utterance as a lowercase word unigram TF-IDF vector, using English stopwords, smooth document frequency, sublinear TF and L2 normalization. Fit the vocabulary and IDF on original training questions and history utterances only, excluding conversations whose article title appears anywhere in test. No test rewrites in the feature fitting corpus. Score context relevance with cosine similarity. A segment with zero vocabulary overlap scores zero. Score the current question from its normalized string for both members.

## Registered methods

* Current question alone is the information control.
* Title control adds the mean of similarity to the article title and similarity to the section title to the current-question score.
* Recent dialogue baseline adds to the title control the mean similarity to the previous user question and previous answer.
* Full dialogue comparator adds to the title control the highest similarity among earlier user questions, plus the highest among earlier answers, using half weight for each.
* User context adds half the best earlier user-question similarity to the title control. Answer context symmetrically uses only the best answer. These source ablations retain metadata and current wording on every case.
* Paired off-topic user-history control replaces the earlier user questions, and only those questions, with the matched partner's questions. Full answers and article/section titles stay correct. A second off-topic control replaces both earlier conversational roles while retaining correct title and section. Identical current wording makes the swaps plausible on their face. The controls are adversarial because their donor produced the competing rewrite.
* Metadata-free full and user-only baselines repeat their corresponding formulas without the title or section contribution. This checks the degree to which article names identify the options.

The primary contrast is full dialogue minus article/section/current-question control on top-1 identification. Report 10,000 pair-level percentile bootstrap resamples (seed 902811), paired gains and losses, and an exact two-sided sign test on nonzero pair totals. The estimand weights all sampled conversations equally. Recent dialogue, source ablations and off-topic histories are descriptive comparisons.

## Antecedent diagnostics

Before scoring, derive two overlap indicators using lowercase alphanumeric tokens after removal of scikit-learn's fixed English stopword set. A user-supported target has at least one word in the human rewrite and in an earlier user question which occurs in neither the original current question, article title nor section title. A user-exclusive target additionally requires such a word to be absent from every earlier answer. Symmetric answer-supported and answer-exclusive flags use the reversed roles. Show counts, full, title, user-only, answer-only, and swapped-user accuracies for these strata. Indicators use held-out rewrites for evaluation stratification only. An overlapping word may be incidental and does not constitute a human annotation of an antecedent span.

Primary and diagnostic results should be reported even when metadata solves almost every pair or the strict overlap stratum is small. Release only source dialogue/turn IDs, hashes, flags, scores and derived counts. Record any concrete archive inconsistency and correction before scoring.
