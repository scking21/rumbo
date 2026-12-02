# Full-dialogue factual-support transfer

Read [RESULTS.md](RESULTS.md) for the matched comparison. The [frozen protocol](PROTOCOL.md), [verbatim prompts](prompts.json), [source identifiers and assignments](sample.json), [packet hashes](freeze.json), [first judgments](first), [closure record](closure.json) and [case-level scores](results.json) accompany it. The packet builder uses the original draw and fixed seed. The public artifacts preserve upstream identifiers, class labels and turn numbers. Full dialogues and generated summary sentences can be rebuilt privately from the pinned source.

## Reproduce the scoring

Use Python 3.11 or newer. From this directory, fetch the upstream file once to a separate location, or supply a preexisting local copy with the registered SHA-256. After the download, replay uses only local files.

```sh
mkdir -p /tmp/modal-replay
python fetch_source.py /tmp/modal-replay/annotations.json
python replay.py /tmp/modal-replay/annotations.json
sha256sum -c --quiet MANIFEST.sha256
```

The replay verifies the pinned upstream bytes, frozen protocol and input hashes, all four reconstructed packet hashes, all available first responses, and every recorded aggregate and case score. To regenerate the private prompts and assignment index separately, use a new output directory.

```sh
python build.py /tmp/modal-replay/annotations.json /tmp/modal-replay/packets /tmp/modal-replay/index.json
cmp sample.json /tmp/modal-replay/index.json
```

For fresh model judgments, launch a separate native reader for each private packet with conversation forking disabled. Use the stored desk template, inserting the assigned packet path and a new receipt path. Record the first response, seal all four receipts, then run scoring on the independently collected outputs. The model interface did not expose a reproducibly pinned snapshot or decoding controls.

The upstream annotation file is pinned to revision `fdec07df7ed239360c1f7d4b69f67c5289a335d0`. SHA-256 is `e4b63635483d9e9c6c9474940ad16d09a1f8d0b478ab165dc4380846414eb6b0`. [DiaSumFact source at the pinned revision](https://github.com/731935354/Dia-Sum-Fact/tree/fdec07df7ed239360c1f7d4b69f67c5289a335d0)
