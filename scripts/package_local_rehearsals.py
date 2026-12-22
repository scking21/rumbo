#!/usr/bin/env python3
"""Build an explicitly opted-in complete local Codex plugin. Never install or upload it."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import zipfile

if __package__:
    from .package_release import build_local, pretty, write_zip
    from .package_rehearsal_overlay import ALL_FILES, build_overlay
else:
    # Isolated (-I) builds import only the reviewed scripts next to this file.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from package_release import build_local, pretty, write_zip
    from package_rehearsal_overlay import ALL_FILES, build_overlay


def payload(archive):
    with zipfile.ZipFile(archive) as source:
        names = source.namelist()
        if len(set(names)) != len(names) or not all(n.startswith("rumbo/") for n in names):
            raise ValueError("unexpected local plugin archive structure")
        return {n[len("rumbo/"):]: source.read(n) for n in names}


def build(root, target):
    with tempfile.TemporaryDirectory(prefix="rumbo-local-rehearsals-") as stage:
        base, overlay = Path(stage)/"base.zip", Path(stage)/"optional.zip"
        build_local(root, base)
        build_overlay(root/"scripts/rehearsal-overlay", overlay, include_selector=True)
        files, extras = payload(base), payload(overlay)
    if set(extras) != ALL_FILES or set(files) & set(extras):
        raise ValueError("optional scope differs from the explicit five-file payload")
    codex = json.loads(files[".codex-plugin/plugin.json"])
    portable = json.loads(files["plugin.json"])
    if codex["name"] != "rumbo" or portable["name"] != "rumbo" or codex["version"] != portable["version"]:
        raise ValueError("local and portable plugin identities must agree")
    version = codex["version"] + "+rehearsals.1"
    codex["version"] = portable["version"] = version
    published = portable["extensions"]["com.openai"]["publication"]
    published["release_notes"] = version + " explicitly adds three optional local skills; no new automatic hooks. " + published["release_notes"]
    files[".codex-plugin/plugin.json"], files["plugin.json"] = pretty(codex), pretty(portable)
    files.update(extras)
    return write_zip(target, files), version


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    try:
        digest, version = build(Path(__file__).resolve().parents[1], args.output)
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps({"kind": "local-codex-with-rehearsals", "version": version, "sha256": digest,
                      "installed": False, "uploaded": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
