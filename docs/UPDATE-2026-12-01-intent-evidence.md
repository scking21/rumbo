# December 1 update · Recovering the user's actual decision

The Claude 0.3.46 and Codex-local 0.3.18 adapter candidates add a read-only decision lookup. Use it when a compact handoff leaves out the decision that matters. The first intent update also preserves recorded rejections and their scope in the ordinary handoff. Claude and Codex can consult the same local record.

For example, a user may approve a proof for internal review and reserve the decision to print it. Search for the proof, read the full recorded wording, and carry out the authorized review. If the quote itself conflicts with the conversation, use the original user turn when available. If the deciding turn is unavailable, confirm the missing decision while proceeding with independent work the user did authorize.

## Try the lookup

From a repository checkout, substitute your record path and a question. For the second command, use an item ID returned by the first.

```sh
python3 rumbo/scripts/record.py lookup --record .rumbo/record.json --question "What did we agree about printing the proof?"
python3 rumbo/scripts/record.py lookup --record .rumbo/record.json --item I4
```

Question lookup ranks current items using words from the question and returns competing matches within a character budget. If a question mentions a former name or an explicit historical item ID, lookup can follow the stored replacement links to current successors. Related names can yield multiple candidates. Extra terms in the question can rank a partially matching former name above the intended name, so inspect the returned IDs and scopes. When a complete quote will not fit, look up the item by ID to read it. Stored quotes come from the decision record. They can reflect a recorder's mistake. Exact lookup also exposes status, scope and replacement information to help check whether a decision still applies. [Claude helper specification](../rumbo/SPEC.md) · [Codex-local commitments helper](../openai-plugin/rumbo/skills/commitments/SKILL.md)

## Installed adapter check

In temporary local installations, Claude Code 2.1.333 and Codex CLI 0.172.0-alpha.2 each cached the final runtime with SHA-256 `1211799766167ee6c9950c248dd299b1f3c03b44635572d79bae107776a54529`. Invoking each cached helper directly with “What replaced Larch?” followed R1 (Larch) → R2 (Elm) → R3 (Silver Birch). Both returned the same stored quote, “Keep the proof in the reading room until I approve circulation.” Both reported status `deferred` and scope `reading room only`. Exact lookup flagged R1 as superseded. The test checked helper execution and the record’s bytes. The study did not measure how frequently a live model chooses to call the helper.

## What the integrated lookup recovered

At a 1,500-character limit, the final question lookup displayed the terminal item’s complete quote on all **15/15** hard records. Only **10/15** views contained every quote in the independently specified evidence path. A visible terminal item cannot, by itself, establish a multi-step decision. The initial lookup missed one former name. The final version recovered it by following an explicit two-step replacement chain. That particular case motivated the change, so its improvement is a retest of a known failure.

In the 14 pairs of long and opposite permission decisions, the initial bounded views carried the decisive wording on both sides in **0/14**. Following every displayed pointer recovered both sides in **14/14**, with 28 additional reads at a 1,500-character cap and 84 at 450. The earlier compact view also displayed the target IDs on all 28 sides. These results measure recoverable source text and the work to retrieve it. They do not show that a reader chose the right pointer or interpreted the wording correctly. [Frozen protocol, initial and final product results](../experiments/intent-lookup-validation/README.md)

## What informed this change

| Evidence | Finding | Product decision |
| --- | --- | --- |
| First compact-handoff study | Readers recovered 2/6 decisions in the prior views and 6/6 with the initial revision. | Show scoped rejections and recorded user wording in ordinary handoffs. |
| Five-way record comparison | On 12 difficult answerable records, quote first and two-stage lookup each recovered 10, lexical question retrieval recovered 9, coverage recovered 4, and the compact baseline recovered 0. All five abstained on the three unresolved records. | Add a question-specific route into a crowded record. The figures apply to the prototypes evaluated. |
| Opposite permissions | At 1,500 characters, two-stage lookup produced identical views for 36 pairs with opposite permissions. A later quote repair went from 9/14 to 11/14 on an independent set at 1,500 characters, and from 9/14 to 1/14 at 900. | Return a complete quote or identify the item for a full read. A clipped permission clause can reverse the apparent decision. |
| Original dialogue versus saved summaries | Source-aware retrieval recovered 10/10 decisions on designed source-conflict cases. On 896 human-authored travel dialogues, it retained the sampled user turn in 891, and a simple user-only tail retained it in all 896. | Give preference to available original user wording on a disputed decision. A source ranking method has no demonstrated universal advantage. |
| Changed vocabulary | Replacing recorded nouns with synonyms reduced quote-first evidence retention from 192/192 to 84/192. One lexical method retained 192/192 by showing nearly every item at the requested location. | Show multiple plausible items. A lexical hit is a place to look, and a missed hit leaves the question open. |
| Seven-worker correction study | The existing guide, the proposed 170-word addition, and the option-free reading each got 15/15. With a deciding turn missing, readers carried out independent work and sought the source in all six cases. | Keep the additional prompt experimental. Make the evidence easy to inspect from the working adapters. |

[Initial evidence and primary research](INTENT-HANDOFF.md) · [Five approaches, public corpus and limits](../experiments/intent-recovery-5/README.md) · [Seven-worker study, graders and all 63 answers](../experiments/correction-reconciliation/README.md) · [Integrated CLI validation](../experiments/intent-lookup-validation/)

## Product verification

The strict repository suite passed all 531 tests with Chromium and optional authentication dependencies installed. The adapter suite ran 609 tests with one optional skip. The clean installed-wheel check passed 206 tests. Replaying the integrated lookup against the frozen corpus reproduced the archived per-case JSON byte for byte. The historical reader comparisons can be checked separately from the product suite using the pinned revisions below.

## Timed evidence and replay

The first campaign ran 586 serial batches on 46,257 distinct records. Successful batches totaled 14,404.483 seconds. [First run](intent-evaluation/soak-results.md) · [Timestamped checkpoints](intent-evaluation/soak-batches.jsonl) · [Archived early harnesses](intent-evaluation/historical-harnesses/README.md)

The second campaign ran **11,351 serial batches**, testing **908,080 distinct counterfactual pairs** with **9,080,800 renderer calls**. Credited batch time was **4.01840 hours**; process CPU time was **4.00021 hours**. There were **0 structural errors**. On generated paraphrased questions, the complete pair retained its respective identifier in 97.4% of cases for the quote-first prototype, 9.8% for lexical question retrieval and 9.9% for the original compact view. These fractions measure identifier visibility. Target and distractor IDs have different prefixes in this generator. The equal-wording cases above give a separate test of the lexical methods. [Final results, durations and all arms](../experiments/intent-recovery-5/results/soak.md) · [Gzipped timestamped checkpoints](../experiments/intent-recovery-5/results/batches.jsonl.gz) · [Frozen study code](https://github.com/scking21/rumbo/tree/1fea086f1e2c49a450c4b3e698b19a4b204dbda7/experiments/intent-recovery-5)

The SHA-256 of the first 6,554 decompressed lines is `5aa4e08f2ae344f62c3fff78db13df7dc07e7a1c19933fcffc3362e36d22fcc0`, matching the digest published in chat while the run was underway. The complete uncompressed log has SHA-256 `e0edf7a9f93f8c90000a5aca2496756694b35cc7afbf0d19a2b86ef365b0d639`. [Intermediate receipt](../experiments/intent-recovery-5/results/checkpoint-0616.json)

The timed runs used deterministic renderers. The separate blinded readings evaluated model choices. Results here describe the published fixtures and do not establish a population-wide accuracy multiplier.

For byte-for-byte historical replay, check out the referenced study revision in a separate directory. The original compact-handoff commit is `87880035124978e711ac28a1fde6a4bd55b64a6f`. The correction-study commit is `ca5aace4b293b45745147ad058ae0d970c709917`. The five-way study used the historical record runtime with SHA-256 `f9c09ed8faa1b4657fef85a790ed95adda01c1664ece260542d5fa2ed8142f9a`. Use the linked study commit for that experiment and this update's checkout for the integrated lookup tests. To regenerate the hard-case freeze manifest itself, copy the frozen `fixtures/hard_cases.py` and `fixtures/hard-design.md` into a temporary directory, name the second file `design.md`, then compare the script’s output with `fixtures/hard-freeze.json`.

### Replaying from a source ZIP or a fresh clone

The packaged source ZIP includes the adapter and this note. The larger experiment files are available in Git. [Product experiment and independent fixture replays](https://github.com/scking21/rumbo/tree/760bedcb3f5d01555840b8511750bbdf4099c50f/experiments/intent-lookup-validation) · [Five-way study and full checkpoint archive](https://github.com/scking21/rumbo/tree/1fea086f1e2c49a450c4b3e698b19a4b204dbda7/experiments/intent-recovery-5) · [Correction study and original answers](https://github.com/scking21/rumbo/tree/ca5aace4b293b45745147ad058ae0d970c709917/experiments/correction-reconciliation)

A squash merge gives main a single commit. To reproduce earlier implementations, fetch the reviewed pull-request history from a full clone. The pull ref is maintained by GitHub independently of the contributor branch. These commands locate the combined pull request, fetch that history and check the objects needed by the replay instructions above.

```sh
pr_number=$(gh pr list --repo scking21/rumbo --head codex/rumbo-intent-update --state all --json number --jq '.[0].number')
git fetch https://github.com/scking21/rumbo.git "refs/pull/${pr_number}/head:refs/remotes/origin/rumbo-intent-reviewed"
for revision in 90f267d 1370ccd 271c35d 8788003 ca5aace d33efb3 1fea086
do
  git cat-file -e "${revision}^{commit}" || exit 1
done
```
