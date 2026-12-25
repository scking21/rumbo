#!/usr/bin/env python3
"""Build the Claude Code plugin as one zip, the file a claude.ai account upload takes. Never uploads.

The zip holds the files git tracks under rumbo/, with the plugin folder's contents at the top
(.claude-plugin/plugin.json first level), the layout of the copy a claude.ai account installs.
Fixed times, sorted names and fixed modes make the same commit give the same bytes, so its
SHA-256 names the release. Without git (a source archive), it takes every file under rumbo/
except Python caches.

  python3 scripts/package_claude_plugin.py --out dist     prints the zip's path and SHA-256
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = "rumbo"
STAMP = (2026, 10, 1, 0, 0, 0)


def version(root=ROOT):
    with open(os.path.join(root, PLUGIN, ".claude-plugin", "plugin.json"), encoding="utf-8") as handle:
        return json.load(handle)["version"]


def plugin_files(root=ROOT):
    """Sorted paths under rumbo/, relative to it."""
    try:
        listed = subprocess.run(["git", "-C", root, "ls-files", "-z", "--", PLUGIN], capture_output=True, check=True,
                                timeout=60).stdout.decode("utf-8").split("\0")
        names = [name[len(PLUGIN) + 1:] for name in listed if name.startswith(PLUGIN + "/")]
        names = [name for name in names if os.path.isfile(os.path.join(root, PLUGIN, name))]
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        names = []
        base = os.path.join(root, PLUGIN)
        for folder, dirs, files in os.walk(base):
            dirs[:] = [name for name in dirs if name != "__pycache__"]
            names += [os.path.relpath(os.path.join(folder, name), base) for name in files if not name.endswith(".pyc")]
        names = [name.replace(os.sep, "/") for name in names]
    if ".claude-plugin/plugin.json" not in names:
        raise SystemExit("PLUGIN_MISSING: %s/.claude-plugin/plugin.json is not in the file list" % PLUGIN)
    return sorted(names)


def build(out_dir, root=ROOT):
    """Write rumbo-claude-plugin-<version>.zip in out_dir; return (its path, its SHA-256)."""
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "rumbo-claude-plugin-%s.zip" % version(root))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in plugin_files(root):
            path = os.path.join(root, PLUGIN, name)
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if os.access(path, os.X_OK) else 0o100644) << 16
            with open(path, "rb") as handle:
                archive.writestr(info, handle.read())
    with open(target, "rb") as handle:
        return target, hashlib.sha256(handle.read()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="dist", help="folder to write the zip in (default: dist)")
    args = parser.parse_args(argv)
    path, digest = build(args.out)
    print(path)
    print("sha256 %s" % digest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
