#!/usr/bin/env python3
"""Build an optional three-file overlay, never install it or alter any existing adapter."""
import argparse
import json
from pathlib import Path
import sys
import unicodedata
if __package__:
    from .package_release import write_zip
else:
    from package_release import write_zip

FILES = frozenset({"scripts/rehearse.py", "skills/rehearse-reader-handoff/SKILL.md",
                   "skills/review-change-impact/SKILL.md"})
SELECTOR_FILES = frozenset({"scripts/select_check.py","skills/select-discriminating-check/SKILL.md"})
ALL_FILES = FILES | SELECTOR_FILES
DIRECTORIES = frozenset(str(parent) for name in ALL_FILES for parent in Path(name).parents if str(parent)!=".")

def staging_preflight(root,wanted=FILES):
    """Check static staging roots before packaging. Never modify them; no check is a host identity attestation."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError("select an ordinary, already prepared staging directory")
    root=root.resolve()
    recognized=False
    for manifest in (".claude-plugin/plugin.json",".codex-plugin/plugin.json"):
        path=root/manifest
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("unexpected staging manifest link")
        if path.is_file():
            with path.open("rb") as f:
                data=f.read(16385)
            if len(data)>16384 or not isinstance((obj:=json.loads(data)),dict) or obj.get("name")!="rumbo":
                raise ValueError("unrecognized staging manifest")
            recognized=True
    if not recognized:
        raise ValueError("no recognized local Rumbo manifest in the staging directory")
    # Keep packages assembled on a case-sensitive machine safe to carry to a case-insensitive volume.
    fold=lambda text: unicodedata.normalize("NFC",text).casefold()
    for name in wanted:
        cursor=root
        for part in Path(name).parts:
            if cursor.is_dir() and not cursor.is_symlink():
                if any(e.name!=part and fold(e.name)==fold(part) for e in cursor.iterdir()):
                    raise ValueError("case-equivalent staging destination already exists")
            cursor=cursor/part
        path=root/name
        for parent in path.parents:
            if parent==root:
                break
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise ValueError("blocked staging parent path")
        if path.exists() or path.is_symlink():
            raise ValueError("refusing an existing staging destination, even when its bytes match")
    return root

def build_overlay(source, output, staging_targets=(), include_selector=False):
    source,output=Path(source),Path(output)
    if source.is_symlink() or not source.is_dir():
        raise ValueError("expected an ordinary canonical source directory")
    wanted=ALL_FILES if include_selector else FILES
    targets=[staging_preflight(Path(d),wanted) for d in staging_targets]
    # Writing the output must not itself modify a staging target or the canonical files.
    if output.is_symlink():
        raise ValueError("choose the archive file itself, not a symbolic alias")
    real=output.resolve()
    if any(real==r or r in real.parents for r in [source.resolve(),*targets]):
        raise ValueError("write the archive outside all staging and source directories")
    files={}
    for p in source.rglob("*"):
        name=p.relative_to(source).as_posix()
        if p.is_symlink() or (p.is_dir() and name not in DIRECTORIES):
            raise ValueError("unexpected source directory or link")
        if not p.is_dir():
            if name not in ALL_FILES or not p.is_file():
                raise ValueError("unrecognized canonical input")
            if name not in wanted:
                continue
            with p.open("rb") as f:
                data=f.read(262145)
            if len(data)>262144:
                raise ValueError("canonical input exceeds local overlay limit")
            files[name]=data
    if set(files)!=wanted:
        raise ValueError("missing canonical input")
    return write_zip(output,files)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--check-target",action="append",default=[],type=Path,help="optional read-only preflight of an already staged local adapter root")
    parser.add_argument("--with-test-selector",action="store_true",help="also package the optional read-only diagnostic test selector")
    args=parser.parse_args()
    try:
        digest=build_overlay(Path(__file__).resolve().parent/"rehearsal-overlay",args.output,args.check_target,args.with_test_selector)
    except (ValueError,OSError) as exc:
        print(str(exc),file=sys.stderr);return 2
    print(json.dumps({"kind":"optional-local-skills-overlay","sha256":digest,"members":len(ALL_FILES if args.with_test_selector else FILES),
                      "preflighted_staging_targets":len(args.check_target),"installed":False,"uploaded":False}))
    return 0
if __name__=="__main__":
    sys.exit(main())
