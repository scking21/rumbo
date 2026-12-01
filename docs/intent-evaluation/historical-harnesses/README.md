# Replay the first two phases of the intent handoff campaign

These archived runners generated the first 1,120 synthetic records in the original four-hour campaign. The checkpoint log identifies the runner and renderer used for every batch. The later `final` and `endpoints` phases use the runner already committed at `1370ccd` with the renderer at `1370ccd` and `271c35d`, respectively. [Batch checkpoints](../soak-batches.jsonl) · [Phase totals](../soak-results.md)

| Phase | Cases | Renderer commit | Runner SHA-256 | Renderer SHA-256 |
| --- | ---: | --- | --- | --- |
| [start](start.py) | 720 | `90f267ddf5ea73b1a2362853e728da9436a897e7` | `2d8bc8c4bcf8d1ac7692fe342bc0448d74ad0af3f1f5c35de5899e6af0f14d23` | `cefa84782127df3963241d0f932080e75c5856a7cc7a15063d06831be8dc355d` |
| [revised](revised.py) | 400 | `1370ccd4cc732dfc57d0c7e4f35f2078faa654c6` | `d87303870517d4221bb9809486247011087ebfb6899b1fc6c4a863d1e83cad9b` | `84d27d325a46db7df111dd4cbd58f4152a46e81a7999c495984cdcadd8c8bb9b` |

From the repository root, use a full clone with the phase commits and Python 3.12. Each archived runner finds its canonical renderer relative to its own location. Copy it into the corresponding disposable checkout.

```sh
replay=$(mktemp -d)
for phase in start revised
do
  git clone --quiet --no-checkout . "$replay/$phase"
done
git -C "$replay/start" checkout --quiet --detach 90f267ddf5ea73b1a2362853e728da9436a897e7
git -C "$replay/revised" checkout --quiet --detach 1370ccd4cc732dfc57d0c7e4f35f2078faa654c6
for phase in start revised
do
  cp "docs/intent-evaluation/historical-harnesses/$phase.py" "$replay/$phase/scripts/intent_handoff_soak.py"
  sha256sum "$replay/$phase/scripts/intent_handoff_soak.py" "$replay/$phase/rumbo/scripts/record.py"
done
```

For a checkpoint with `entry` set to `claude`, run the canonical CLI through the harness's default path. For a `codex` entry, build the local package from that phase's checkout and pass the extracted helper. Use each checkpoint's `seed` and `requested` values. These three recorded batches cover both archived runners and both entry points.

```sh
python3 "$replay/start/scripts/intent_handoff_soak.py" --seed 100000 --cases 80 --json
python3 "$replay/revised/scripts/intent_handoff_soak.py" --seed 100800 --cases 80 --json
python3 "$replay/revised/scripts/package_release.py" --kind local --output "$replay/adapter.zip"
python3 -m zipfile -e "$replay/adapter.zip" "$replay/adapter"
python3 "$replay/revised/scripts/intent_handoff_soak.py" --seed 100720 --cases 80 --json \
  --cli "$replay/adapter/rumbo/scripts/commitments.py"
```

Independent replays using Python 3.12.14 matched the checkpoint exit status of zero and every field of its `result` object. These counts use the `views.complete`, `views.omitted_evidence` and `views.truncated_status` fields in that order.

| Phase and entry | Seed | Requested | Passed | Complete | Omitted evidence | Truncated status | Wide histories |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| start, canonical | 100000 | 80 | 80 | 24 | 29 | 27 | Unmeasured |
| revised, canonical | 100800 | 80 | 80 | 21 | 46 | 13 | 8 |
| revised, packaged | 100720 | 80 | 80 | 22 | 33 | 25 | 14 |

When comparing JSON, omit the revised runner's local `cli` path, which the published log already omits. The outer `phase`, `entry`, `seed` and `requested` identify the run, `runner` and `code` are the two file digests above, and `status` is the exit code. The recorded `begin` and `end` timestamps describe the original execution.
