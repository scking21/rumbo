# Which menu did “option two” refer to?

A user kept two versions of a shortlist open. The desk copy put Umber second, and the wall copy put Pewter second. The user said “My vote goes to option 2.” Changing only which card the user replied to changes the answer. With an explicit reply target, the prototype recovered the intended option and its exact source card on both sides of **6 of 8 pairs**. A straightforward reply-link reader added after the first run also scored **6 of 8**. Both text-only methods scored **0 of 8**. Their inputs were identical within each pair, so neither could recover both opposite answers.

## Results

We scored the literal option name or a request for clarification. Of 45 authored cases, 33 had a determinate choice and 12 called for clarification. Latest honors a spoken card heading and otherwise uses the last card. Consensus considers all available cards and can also recognize an explicitly named option. Reply-bound adds the target of the user's reply to the consensus method. All three share the same English parser.

| Method | Correct choice / 33 | Wrong option / 33 | Missed choice / 33 | Correct clarification / 12 | Invented choice / 12 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Latest | 17 | 12 | 4 | 7 | 5 |
| Consensus | 9 | 0 | 24 | 12 | 0 |
| Reply-bound | 28 | 2 | 3 | 11 | 1 |
| Reply-bound, targets removed | 9 | 0 | 24 | 12 | 0 |
| Use linked card, else latest (post-hoc) | 26 | 3 | 4 | 7 | 5 |

| Both sides give the correct option and single source card | Pairs | Latest | Consensus | Reply-bound |
| --- | ---: | ---: | ---: | ---: |
| Switch reply target, keep every word fixed | 8 | 0 | 0 | 6 |
| Keep target fixed, reorder or insert a choice on its card | 4 | 2 | 0 | 4 |

The post-hoc reader uses any valid linked card and otherwise applies Latest. It tied reply-bound on both pair tests. It invented five selections across the unresolved cases, four after falling back to the latest card. One additional wrong answer came from following the transport link when the user explicitly named a different card. The primary gain on the counterfactual pairs came from having the link. [Follow-up rule](LINK-COMPARATOR.md)

The 21 controls include byte-identical menus, the same choice unchanged between two reordered menus, a missing target, an out-of-range ordinal, and a user explicitly naming a different card from the one they replied to. Reply-bound chose correctly on 8 of 9 determinate controls. It handled 11 of 12 unresolved controls. Consensus scored 8 of 9 and 12 of 12. Removing the reply targets reproduced the consensus output including its citations on all 45 cases. Consistently renaming every message ID preserved every prediction. [Full outputs and per-case source IDs](results.json)

**Six reply-bound failures.** On both sides of “Go one up from the bottom,” the parser picked the bottom item. It missed both choices in a pair of prose offers because it requires a heading and a marked list. It treated “The first one has a window” as a selection, and abstained on “Skip the second and keep the first.” Binding the right card resolves only one part of the utterance.

## What Rumbo can currently observe

The local Claude adapter reads compatible transcript rows for lexical quote checks. We ran its actual `check --transcript` command twice on the Umber conversation. Both “Choose Umber” and “Choose Pewter” passed with the same true quote. Substituting an invented quote failed with `UNVERIFIED`. Each run included the simulated reply target as an extra row field. The adapter separately recognizes structured AskUserQuestion results by tool-use ID. Ordinary free-text quote verification does not use a replied-to menu. The local Codex adapter reads explicit records and disables transcript verification. The hosted Sites runtime documents project events and submitted artifacts. None of these reviewed interfaces supplies this prototype's free-text reply target. We inspected repository interfaces and ran the local CLI. Host telemetry availability was untested. [Claude transcript reader](../../../rumbo/scripts/record.py#L1580) · [Codex adapter](../../../openai-plugin/rumbo/scripts/commitments.py#L53) · [Hosted data inventory](../../../openai-sites/PRIVACY.md)

## Design and replay

The prior MultiWOZ trial explicitly excluded interpretations like “take the second one.” This experiment gives each method the full spoken exchange. Each line in the input file contains transcript-compatible turns and a separate simulated host field, `reply_to`, that points to a message, never an option. Methods see only turns and that field. The evaluator joins the separate key after prediction. All multi-card conversations explicitly keep both offers open. Repeated names denote the same entity. A user-selected reply target is assumed trustworthy. A transcript's preceding-message pointer alone would not establish that relationship. [Prior trial](../../intent-recovery-5/multiwoz/README.md) · [Transcripts](turns.jsonl) · [Answer key with reasons](key.jsonl)

One author froze the shared parser and metrics after designing it around three pilot phrases, then authored the scored cases and froze their keys before the first run. The eight reply-target pairs use different wording families from the pilots. The secondary menu edits and controls include familiar ordinals. Controlled counterfactuals are dependent observations. The scores measure a deterministic parser on selected English cases, with synthetic link metadata and no participant or production-traffic sample. [Protocol](PROTOCOL.md) · [Design hashes](DESIGN.sha256) · [Input hashes](FROZEN.sha256) · [Methods](methods.py)

Run from this directory in the Rumbo checkout with Python 3.9+ and its standard library. The replay checks input hashes and pair construction, scores every arm, and invokes the repository CLI on temporary records. A replay with a different Python hash seed reproduced the saved output byte for byte.

```sh
python3 evaluate.py --out /tmp/menu-reference-results.json
cmp results.json /tmp/menu-reference-results.json
```
