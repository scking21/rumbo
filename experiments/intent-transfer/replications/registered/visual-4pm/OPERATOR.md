# Run the independent panel review

Use this folder as the study root. No reader has been run as part of packet preparation. Keep the key, source, manifest and other packets out of reader context. The operator can verify integrity before assignment with the following command.

```sh
python -B source/verify.py
```

1. Assign consecutive reader IDs starting at R01, with a preferred total of three or six. Use a distinct agent or independent person for every ID. Each may read exactly one packet. Existing distinct agents from other tasks or the earlier pilot can participate if they have never seen these panels, this study's source or scoring key, or another reader’s answers. Exclude the packet author. Do not have a single agent act as several readers. Fresh agents can receive just their assignment without the parent conversation. For reused agents, send the same narrow task individually. Keep readers isolated until submissions close.
2. Give each reader only the absolute study root and the path to its own packet. The dispatch text below can be used unchanged apart from the ID and root. Ask the reader to open the two named PNGs with `tools.view_image` and inspect their displayed pixels in a subsequent inference step. The image call must display each image to the reader. A file hash or successful command exit cannot establish inspection.
3. Create `run/` at collection time. Save the original first submission unchanged as `run/R01.original.txt` (and analogously for the other sessions). Keep six JSON objects, one per line, in `run/R01.jsonl`. Preserve missing answers and the original reasons. The scorer accepts partial response files and includes the unreturned trials. For any mechanical transcription from chat formatting to JSONL, retain the original and note the change in the session record. Do not coach, correct individual trials, or reassign readers after seeing answers.
4. Enter one JSON object per assigned reader in `run/sessions.jsonl`. Record the reader ID, a distinct pseudonymous `worker_ref`, prior pilot status and model family if known. Add a map from actually observed PNG basenames to independent tool-trace references when such traces are accessible. A self-report goes in the response’s `viewed` array. Leave `view_trace` empty when the operator cannot independently inspect the tool transcript. The scorer reports both measures. Close collection before joining submissions to the key.
5. To score the collected answers, run `python -B source/score.py run > run/scored.json`. Report per-arm numerators and assigned denominators, unresolved and unique subsets, missing responses, and image-view adherence. Record the source manifest hash with the eventual report. No deployment or external posting is part of packet preparation.

**Dispatch text for one reader**

> You are reader Rxx. Open only `packets/Rxx.md` under STUDY_ROOT and the two PNGs that packet names under its `assets/` directory. Inspect each assigned PNG with an actual `tools.view_image` call from functions.exec and display the result with `image(result.image_url)`. Complete the six independent requests in the specified JSONL format. Return your first answers to the operator. Other packets, source, scripts, keys and other readers’ answers are outside your assignment.

**Reader API example**

```js
const result = await tools.view_image({path: absolutePathFromPacket});
image(result.image_url);
```

**Session record shape**

```json
{"reader":"R01","worker_ref":"independent-worker-01","prior_pilot":"unknown","model_family":"unknown","view_trace":{}}
```

The stdlib verifies and scores the frozen materials. Regenerating PNGs requires Pillow 13.0.0 and its bundled default font. The authoring interpreter was CPython 3.12.14. Pillow reported FreeType 2.14.3 and zlib 1.3.1. Rebuild in a separate copy with `python -B source/build.py`, then run `python -B source/verify.py` in that copy. The SHA manifest covers frozen files and intentionally excludes later submissions.
