# Can English example memory recognize a request in Spanish?

The earlier MultiWOZ study measured whether an agent preserved a constraint. Here the outcome is the official intent attached to an independently collected virtual-assistant request. A later agent may receive a request in another language while its labeled examples are in English. The three tasks of asking, creating and removing are deliberately represented in three similar everyday domains.

## Design fixed before scoring

Use MASSIVE 1.0 en-US and es-ES. Take all official test IDs for the nine alarm, calendar and lists intents. Each test ID supplies one English request and its Spanish localization. The two languages are paired measurements. The primary endpoint is the mean of nine per-intent recalls. Also report exact top-one accuracy, coverage and representative failures. The closed list of labels is supplied to every method.

1. Select 2,048 unique IDs by hashing all official training IDs without accessing their labels. Keep the aligned English and Spanish strings as a translation resource. This pool can include unrelated intents.
2. From the remaining training IDs take 32 per intent by a second deterministic hash. All nine labels receive the same memory budget. Retain the Spanish counterparts of these 288 labeled English records exclusively for the target-language control.
3. Use word unigrams and within-word, boundary-marked character trigrams with training-index inverse document frequency. Score by binary TF-IDF cosine similarity. The five closest positive-scoring examples vote by similarity. Break equal scores deterministically. Abstain if every similarity is zero.
4. Compare English query to English memory, Spanish query directly to English memory, and Spanish query to Spanish labeled memory. For the transfer method, retrieve the five closest Spanish strings in the aligned pool. Each corresponding English string contributes its distribution of votes from English memory. Weight these votes by Spanish similarity. Scramble the English/Spanish pairing by rotating the hash-ordered English pool by one position as a negative control.
5. Preserve one prediction per method per held-out ID. Repeat the primary comparison after removing test IDs if either language's normalized utterance occurs in its own language anywhere in the fitted resources. Report a paired stratified bootstrap interval for the macro-recall improvement over direct Spanish-to-English matching. No validation or test utterances enter the vectorizers, index or design selection.

A translation pair is extra supervision, even without an intent label. Spanish target labels are reserved for scoring and the separate Spanish labeled control. The test answers describe requested operations. They cannot establish the scope, recipient, currentness or authorization of an external action.
