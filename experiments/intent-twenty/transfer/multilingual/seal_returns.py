"""Record first-return hashes and task identities without interpreting answer labels."""
from prepare import ROOT, digest, freeze

TASKS = {
    "en-US-A": "reader_ena", "en-US-B": "reader_enb",
    "es-ES-A": "reader_esa", "es-ES-B": "reader_esb",
    "de-DE-A": "reader_dea", "de-DE-B": "reader_deb"
}


def main():
    receipts = []
    hashes = []
    for packet, task in sorted(TASKS.items()):
        path = ROOT / f"returns/{packet}.json"
        if not path.exists():
            raise RuntimeError(f"return is still missing: {packet}")
        h = digest(path)
        hashes.append(f"{h}  {path.relative_to(ROOT)}\n")
        receipts.append({
            "packet": packet, "task": f"/root/multilingual_data/{task}",
            "fork_turns": "none", "model_override": None,
            "packet_sha256": digest(ROOT / f"packets/{packet}.json"), "return_sha256": h
        })
    manifest = ROOT / "RETURNS.sha256"
    contents = "".join(hashes)
    if manifest.exists():
        assert manifest.read_text() == contents
    else:
        manifest.write_text(contents)
    freeze(ROOT / "reader_receipts.json", {
        "method": "Six separately spawned native Codex model-reader contexts; no conversation history forked. Each was asked to read only its own packet, save the raw first-answer array, and send a packet-name-only completion acknowledgment. No feedback, examples, correction or resampling.",
        "runtime_identity": "Codex agent session; exact model snapshot, decoding parameters and model pretraining corpus were not exposed. No model override was requested.",
        "returns_manifest_sha256": digest(manifest), "assignments": receipts
    })
    print("Sealed six first-return files.", digest(manifest))


if __name__ == "__main__":
    main()
