# Opt-in qualifier repair

Frozen implementation SHA-256 `9261eed489961eb3335fba409c1879e6637f816a535acfa2639cd428267ce1de`. It imports the study's quote-first candidate `e8667f760d…`. Import the study directory on the Python path and call `qualifier_repair.render(record, question, max_chars=1500)`. This is a standalone experimental renderer.

The wrapper preserves the original view when it already shows complete quotes for the close lexical matches and contains no exposed quote excerpts. It revisits displayed excerpts and omitted entries among the first four close matches. A close match has at least 65% of the highest positive lexical score under the frozen ranking.

For each entry it first tries to display the entire recorded quote with the recorded scope. If that cannot fit, it requests the full entry by ID before deciding. It may also show a set of complete sentences containing lexical permission, restriction or condition cues. All recognized sentences must fit together. Any room left may show one sentence matching the question. If the set cannot fit, the wrapper displays the lookup request alone. It uses the remaining budget for the frozen view's other rows.

## Development measurements

The comparison used the prior 72 synthetic opposite-permission pairs. Each cap produced 144 views from each renderer. These are development measurements on the templates that motivated the repair.

| Python character cap | Pairs with both decisive phrases, frozen → wrapper | Exposed action without decisive phrase, frozen → wrapper | Permitted cases requiring full quote, wrapper / 72 | Complete near-name decoy quotes, frozen → wrapper / 144 |
|---:|---:|---:|---:|---:|
| 300 | 48 → 72 | 36 → 0 | 36 | 144 → 33 |
| 750 | 66 → 72 | 6 → 0 | 36 | 144 → 144 |
| 1,500 | 66 → 72 | 6 → 0 | 36 | 144 → 144 |
| 30,000 | 72 → 72 | 0 → 0 | 0 | 144 → 144 |

At the three operating caps, all 36 long positive decisions require a full-quote read even when their decisive words appear. The 36 short positive quotes fit in full. The 36 long withheld cases also require lookup. No opposite pair yielded identical wrapper outputs in this matrix. At 300 characters the narrower focus displaced 111 of the 144 near-name decoy quotations.

On the seven earlier quote-first practice test families, six passed. The original assertion that a terminal qualifier must appear inside a single oversized, unpunctuated sentence failed. In that case the wrapper withheld the entire sentence and requested its source by ID. All 800 additional randomized trials respected the cap and preserved the input record.

The wrapper inherits lexical retrieval failures. Unrecognized qualifiers can occur in sentences it omits. Its incomplete-quote line requests retrieval but does not enforce the request. A reader still needs access to the full record and may ignore the prompt. The observed qualifier exposure does not establish how a downstream agent will answer or act.

Run `python development.py` in this directory to reproduce the matrix. The generated counts are in `development-results.json`.
