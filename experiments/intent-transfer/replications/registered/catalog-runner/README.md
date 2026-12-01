# CLINC capability-catalog removal

This runner implements the independently frozen two-catalog protocol in [catalog-2pm.json](catalog-2pm.json). The checkpoint is 2 p.m. Central on December 1, 2026 (20:00 UTC). Preparation used invented score arrays only.

## Operator commands

From this directory, verify the implementation and run the data-free self-test.

```sh
sha256sum -c SOURCE-SHA256SUMS
python -B catalog.py self-test
```

At the scheduled checkpoint, run the following commands in order. The destination must be new. The program stages outputs in a temporary sibling directory and publishes them together after the fidelity checks pass.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -B catalog.py simulate \
  --cache /workspace/scratch/rumbo-transfer/out-of-scope \
  --reference /workspace/rumbo-transfer-lab/experiments/intent-transfer/out-of-scope \
  --out /workspace/scratch/rumbo-transfer/stage2-results
python -B catalog.py replay --out /workspace/scratch/rumbo-transfer/stage2-results
```

The installed refit environment matches the previous benchmark. It uses CPython 3.12.14, scikit-learn 1.8.0, NumPy 2.3.5, SciPy 1.17.0, joblib 1.5.3 and threadpoolctl 3.6.0. The self-test and replay need only Python 3.10+ and its standard library.

## Inputs and invariants

The original source and artifact digests below are verified at run time. A missing source JSON file in the read-only cache is retrieved from the published revision and verified in memory. The original study directory must contain its two scripts, action map, published score projection and published results.

| Input | SHA-256 |
| --- | --- |
| Frozen catalog specification | `ee2ebc7faf783afab69fc3b6c6b067d18fa5b31c61988c676c388834377bed96` |
| CLINC data_full.json | `36923c3705a59e08fe9c3883d8bc2dd966ef93e22cb78ac41171782a698d56e0` |
| CLINC domains.json | `b947b579d3b8e74b06f93b01083d8efaff2888b43a3e362533bd88a6e1211b3a` |
| Original rebuild.py | `110cf911e4faa78da829e87a3e8a20c4de37d2224b9d267be23980644ca9e8b2` |
| Original score.py | `8cdd70750e20350e99891b34b7871f871e2b3b08cbb55e37828128cc3644574a` |
| Original actions.tsv | `d86af792c4a961aec18c1cb2f64edf45e7eee3b573e035c4fd489f2776cc7c3c` |
| Original scores.tsv.gz | `15c7d23e8e49161686dc369d6eb4777e7cdc3910f0f278e802ab673e3dd943cf` |
| Original results.json | `210cbdee4ab103b2db87248e1840ea455ecefffe8b118a8803b8e6405c42c5cf` |

Fit the original 150-way linear classifier on the 15,000 supported training examples. Fit both TF-IDF blocks on training text. Each independent one-vs-rest label score remains fixed. Excluding a domain before ranking removes its 15 score columns. This classifier has no neighbor retrieval at prediction time. No model fitting uses validation, test, OOS examples or masks. Every held-out example gets one 150-column score vector.

The two selective policies retain the original strict cutoffs of 0.3063673 (top raw decision score) and 1.1162191 (lead over runner-up). The unconditional dispatch policy provides a separate reference. Each catalog runs alone, with all 135 retained IDs available. Ranking uses full precision and ascending global class ID on ties. The original seven-decimal conversion applies to the winning score and the unrounded winner–runner difference before thresholding. Late veto changes a disallowed commitment to HOLD. Early masking ranks the available scores first and recomputes its two gate inputs.

The refit must reproduce the published gold ID, first and second IDs, seven-place top score and margin on **all 5,500 original test rows**. Counts of supported right, supported wrong, supported holds, OOS dispatches and OOS holds must equal the following published numbers for the full catalog.

| Rule | Supported right | Supported wrong | Supported hold | OOS dispatch | OOS hold |
| --- | ---: | ---: | ---: | ---: | ---: |
| Always | 4,171 | 329 | 0 | 1,000 | 0 |
| Score | 3,361 | 52 | 1,087 | 39 | 961 |
| Margin | 3,054 | 23 | 1,423 | 28 | 972 |

The self-test exercises ties, removal of both initial leaders, strict cutoff equality, rank-before-rounding, recomputed masked margins, a reopened late hold, unavailable semantic gold, and the paired transition categories. It opens no corpus, model or recorded benchmark predictions. [Pinned upstream source, commit 828f809](https://github.com/clinc/oos-eval/tree/828f8093932c8fe6ca7936c3d2e52903b1c523de/data) · [Original authors and release license](https://github.com/clinc/oos-eval/tree/828f8093932c8fe6ca7936c3d2e52903b1c523de)

## Output scope

| Artifact | Contents |
| --- | --- |
| all-scores.tsv.gz | 5,500 keyed test rows, each with its gold ID and all 150 scores at round-trip precision. |
| actions.tsv | Integer ID, intent name and domain for each score column. A gold of −1 means original OOS. |
| decisions.tsv.gz | 33,000 keyed rows across two catalogs and three operating policies. Each row gives full and masked winner, runner, score and margin, then all three arm decisions, outcomes and paired late-to-early transition. An emitted HOLD means no dispatch. |
| results.json | Per catalog, policy, stratum and arm, all outcome counts and stratum-conditional rates, explicit zeros, and correct available dispatches among commitments. The late-to-early paired cells separate correct and wrong reopenings and lost commitments. The full-catalog count cross-check appears once. |
| provenance.json and SHA256SUMS | Source, runner, package and output hashes or versions. |

Available, removed and original-OOS strata have 4,050, 450 and 1,000 rows respectively for each catalog. The outputs retain original split and zero-based example index to aid audit. The runner only simulates label emission. It writes local numerical artifacts and contains no operation-dispatch client.
