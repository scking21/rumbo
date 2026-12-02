# How much clarification does this search request warrant?

Registered 2026-12-02 before reading the ClariQ test labels, fitting predictors or reading individual train/development labels. The upstream README and evaluation script were consulted. The README exposes a few illustrative requests. No challenge submissions or test results informed this specification.

## Population and target

Use the entire official ClariQ single-turn test split, one row per unique topic (the conversation opening). Repeated facet, answer and question rows must agree about the topic's request and human 1–4 clarification-need label. Verify split-disjoint topic identifiers and normalized request strings. Use the official train and development topics in their prescribed roles. A normalized exact duplicate across splits is excluded from the later split and reported. A conflicting within-topic label is an error to investigate before scoring. The authors describe the test topics as newly collected. Their training collection partly extends Qulac. No question, answer, topic ID, facet, retrieval result, or private data enters any predictor.

The endpoint is the annotators' assessed need to clarify an initial open-domain search query. A score of 1 means self-contained and 4 means highly ambiguous. Levels 2 and 3 express intermediate need. This is a measured proxy for uncertainty about intent in search, with no claim about optimal user experience or board-specific authorization.

## Frozen comparisons

1. Prevalence model gives each case the four class proportions from the training fold with one pseudo-count per class.
2. Lexical model uses L2-regularized multinomial logistic regression on a concatenation of word unigrams/bigrams and character-within-word 3–5 grams, sublinear TF, with separate L2 normalization for each block. Keep features occurring in at least two training inputs.
3. Semantic model uses the same classifier on mean-pooled, L2-normalized 384-dimensional frozen all-MiniLM-L6-v2 sentence embeddings. Use the model card's attention-mask pooling and 256 wordpiece limit. No task-specific transformer tuning.
4. Combined model concatenates (2) and (3) with unit-weight feature blocks, for a preregistered paired comparison to (2). No model sees the test labels for fitting or selection.

For each learned model tune only inverse regularization strength in [0.1, 1, 10, 100] on the official dev split, minimizing mean ranked probability score; resolve numerical ties within 1e-12 in favor of the smaller C. Refit with the winning C on train + dev before making one prediction per test topic. Publish the chosen C and all development scores. Four-class probability argmax breaks ties toward the lower label. Train-only selection and inference do not load the test labels. Save a hash of predictions before accessing the official test gold.

## Measures and uncertainty

Primary score is mean ranked probability score (RPS), the average, over the three ordinal thresholds, of the squared difference between the predicted probability of being at or below that threshold and the corresponding binary outcome. Lower is better. Report combined minus lexical with a paired percentile interval from 10,000 topic bootstrap resamples, fixed seed 274901. Report per-model RPS, exact matches, ordinal absolute error, the challenge's support-weighted F1, and counts of asking and missing cases using a high-need threshold of gold ≥3 and predicted P(gold ≥3) ≥0.5. The 3/4 threshold defines this study's high-need action. It does not equate every level-2 case to a useless clarification. The diagnostic decomposition includes a stricter ≥4 gold and probability threshold using the same 0.5 rule. Always-ask and always-answer actions bracket the fixed-rule costs; present false asks and misses separately.

A language-form transfer diagnostic defines the request opening as the first two lowercase alphanumeric words; a test opener is unseen if absent in all train and dev topics. Show the count and paired results on seen and unseen openings. All official test topics are held out even when their openings were seen. Report exact input overlap, per-class support, and the distribution shift from train + dev.

Optional blinded reader: before seeing any test labels or scores, record an independent fresh model's 1–4 score and explicit four-class probability forecast (total 100) for each test request. Give it only opaque IDs and original requests in hash order plus the upstream label definitions and generic scoring instructions. No internet, examples, retrieval or underlying dataset name. Freeze response hash before reveal, state exposure to public training data is unknown, and report its descriptive scores even if it underperforms. The registered primary supervised contrast remains unchanged with or without a reader.
