# 03 · Retrieve the intended artifact

Given a natural-language request, current folder and visible artifact inventory, open the exact ID or ask for clarification. Five generated artifacts share one display name. A sixth artifact shares a folder with the intended item, and a seventh has a longer, similar title. Queries use absolute and relative paths, conversational folder relationships, exclusions, local and global recency, and unresolved constraints. Distinct directories deliberately repeat leaf names and sometimes reverse two directory components. All paths are strings in a POSIX-style data model. Retrieval does no I/O.

The comparator matches titles and normalizes literal paths relative to the current folder, ranks folder-component overlap, applies requested recency and clarifies ties. The candidate also interprets parent/child order, negative scope, current and parent folders, and incidental comparisons. It applies the temporal selector to the surviving copies. Both read exactly the same public case. A separate generator samples a world and selects the expected identity from its construction roles and timestamps. Neither predictor receives the family, seed, answer or construction roles.

The score is exact equality of the complete action object, including ID on opens. Zero matches, unresolved references and equal latest timestamps require clarification. Explicit place constrains the selection independently of edit time. “Only if newest overall” additionally requires that the copy at the requested location beats every other same-title copy.

| Evaluation | Cases | Baseline exact | Candidate exact |
|---|---:|---:|---:|
| Development seeds 0–2047 | 2,048 | 1,292 (63.1%) | 1,823 (89.0%) |
| Fresh seeds 90000–92047, same generator | 2,048 | 1,205 (58.8%) | 1,790 (87.4%) |
| Independently authored hand cases | 15 | 10 (66.7%) | 14 (93.3%) |

On fresh seeds the candidate corrected 585 baseline errors and introduced zero regressions. The candidate clarified all 156 requests anchored to another document, which require looking up the anchor's folder. It incorrectly opened 102 older documents whose location was explicitly conditional on being newest overall. It answered the other 22 cases in that conditional family correctly because the local copy happened to be newest. In the hand set both methods asked for clarification on “the Brass folder, the one inside Exhibit,” which uniquely identified an artifact. The candidate handled the other 14. The hand cases and their gold were authored separately before predictor scoring.

Run `PYTHONDONTWRITEBYTECODE=1 python evaluate.py` from this directory to see every slice and paired result. Each synthetic block had 2,048 distinct public cases even after discarding IDs and row order. The largest serialized public case was 1,005 bytes. Fifteen synthetic families share templates and world structure. Results characterize these controlled cases. Live search, natural query frequencies, typo tolerance, file permissions, symlinks and the effects of actually opening documents were outside this experiment.
