"""Optional archive parity on local plugin shapes. Do not install, register or run actual adapters."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from scripts.package_release import build_local

ROOT=pathlib.Path(__file__).resolve().parents[1]
PACK=ROOT/'scripts/package_rehearsal_overlay.py'
SOURCE=ROOT/'scripts/rehearsal-overlay'
EXPECTED={'scripts/rehearse.py','skills/rehearse-reader-handoff/SKILL.md','skills/review-change-impact/SKILL.md'}

class OptionalOverlayTests(unittest.TestCase):
    def test_overlay_is_optional_exact_and_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);a=root/'a.zip';b=root/'b.zip'
            for target in (a,b):
                command=subprocess.run([sys.executable,str(PACK),'--output',str(target)],capture_output=True,text=True)
                self.assertEqual(command.returncode,0,command.stderr)
                receipt=json.loads(command.stdout);self.assertIs(receipt['installed'],False);self.assertIs(receipt['uploaded'],False)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with zipfile.ZipFile(a) as z:
                self.assertEqual(set(z.namelist()),{'rumbo/'+p for p in EXPECTED})
                for p in EXPECTED:self.assertEqual(z.read('rumbo/'+p),(SOURCE/p).read_bytes())
    def test_local_assemblies_support_same_overlay_without_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);original=root/'original.zip';build_local(ROOT,original)
            with zipfile.ZipFile(original) as z:z.extractall(root/'codex')
            # Source is public, historical root is from the marketplace's existing manifest; no host installation.
            mp=json.loads((ROOT/'.claude-plugin/marketplace.json').read_text())
            local=next(p for p in mp['plugins'] if p['name']=='rumbo')['source']
            claude_root=ROOT/local
            self.assertTrue((claude_root/'.claude-plugin/plugin.json').is_file())
            shutil.copytree(claude_root,root/'claude/rumbo',ignore=shutil.ignore_patterns('__pycache__'))
            command=subprocess.run([sys.executable,str(PACK),'--output',str(root/'overlay.zip')],capture_output=True,text=True)
            self.assertEqual(command.returncode,0,command.stderr)
            def snapshot(base):return {p.relative_to(base).as_posix():p.read_bytes() for p in base.rglob('*') if p.is_file()}
            with zipfile.ZipFile(root/'overlay.zip') as z:
                for name in ('codex','claude'):
                    staged=root/name/'rumbo'; before=snapshot(staged)
                    self.assertFalse(EXPECTED & before.keys())
                    z.extractall(root/name);after=snapshot(staged)
                    self.assertEqual(before.keys()|EXPECTED,after.keys())
                    self.assertEqual({k:after[k] for k in before},before)
                    for f in EXPECTED:self.assertEqual(after[f],(SOURCE/f).read_bytes())
                    trial=subprocess.run([sys.executable,'-I','-S',str(staged/'scripts/rehearse.py'),'--help'],cwd=root,capture_output=True,text=True)
                    self.assertEqual(trial.returncode,0);self.assertIn('inventory',trial.stdout)
    def test_preflight_rejects_collisions_without_writing_and_never_mutates_staged_roots(self):
        from scripts import package_rehearsal_overlay as module
        for fault in ('duplicate','different','dangling','parent-is-file','parent-link','output-in-target','clean'):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as temp:
                base=pathlib.Path(temp);root=base/'stage';manifest=root/'.codex-plugin/plugin.json'
                manifest.parent.mkdir(parents=True);manifest.write_text('{"name":"rumbo"}')
                out=base/'overlay.zip';out.write_bytes(b'previous artifact')
                item=root/'scripts/rehearse.py'
                if fault=='parent-is-file':item.parent.write_text("blocked")
                elif fault=='parent-link':item.parent.symlink_to(base)
                else:
                    item.parent.mkdir()
                    if fault=='duplicate':item.write_bytes((SOURCE/'scripts/rehearse.py').read_bytes())
                    elif fault=='different':item.write_bytes(b'existing operator content')
                    elif fault=='dangling':item.symlink_to(base/'absent')
                if fault=='output-in-target':out=root/'bookkeeping.zip'
                if fault=='clean':
                    module.build_overlay(SOURCE,out,[root]);self.assertFalse(item.exists())
                else:
                    with self.assertRaises(ValueError):module.build_overlay(SOURCE,out,[root])
                    if fault=='output-in-target':self.assertFalse(out.exists())
                    else:self.assertEqual(out.read_bytes(),b'previous artifact')
                if fault=='different':self.assertEqual(item.read_bytes(),b'existing operator content')
                self.assertEqual(manifest.read_text(),'{"name":"rumbo"}')
    def test_portable_case_collisions_are_not_silently_split_by_linux(self):
        from scripts import package_rehearsal_overlay as module
        for name in ("Skills","scripts/Rehearse.py","skills/REVIEW-change-impact","skills/rehearse-reader-handoff/skill.md","skills/rehearse-reader-handoff/SKILL.md","ſcripts"):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as tmp:
                base=pathlib.Path(tmp);root=base/'stage';manifest=root/'.claude-plugin/plugin.json'
                manifest.parent.mkdir(parents=True);manifest.write_text('{"name":"rumbo"}')
                conflict=root/name;conflict.parent.mkdir(parents=True,exist_ok=True);conflict.write_bytes(b'original')
                out=base/'overlay.zip'
                with self.assertRaises(ValueError):module.build_overlay(SOURCE,out,[root])
                self.assertFalse(out.exists());self.assertEqual(conflict.read_bytes(),b'original')
    def test_output_symbolic_alias_and_staging_ancestor_are_refused(self):
        from scripts import package_rehearsal_overlay as module
        with tempfile.TemporaryDirectory() as tmp:
            base=pathlib.Path(tmp);sentinel=base/'retain.zip';sentinel.write_bytes(b'original')
            alias=base/'new.zip';alias.symlink_to(sentinel)
            with self.assertRaises(ValueError):module.build_overlay(SOURCE,alias)
            self.assertEqual(sentinel.read_bytes(),b'original')
            stage=base/'staged';manifest=stage/'.claude-plugin/plugin.json';manifest.parent.mkdir(parents=True);manifest.write_text('{"name":"rumbo"}')
            existing=stage/'occupied';existing.write_text('preserve')
            aliasdir=base/'aliasdir';aliasdir.symlink_to(stage,target_is_directory=True)
            with self.assertRaises(ValueError):module.build_overlay(SOURCE,aliasdir/'overlay.zip',[stage])
            self.assertFalse((stage/'overlay.zip').exists());self.assertEqual(existing.read_text(),'preserve')
    def test_optional_selector_is_exactly_two_additions_and_refuses_existing_optional_destinations(self):
        from scripts import package_rehearsal_overlay as module
        with tempfile.TemporaryDirectory() as tmp:
            base=pathlib.Path(tmp);root=base/'stage';manifest=root/'.codex-plugin/plugin.json'
            manifest.parent.mkdir(parents=True);manifest.write_text('{"name":"rumbo"}')
            core=base/'core.zip';both=base/'combined.zip'
            module.build_overlay(SOURCE,core,[root]);module.build_overlay(SOURCE,both,[root],include_selector=True)
            with zipfile.ZipFile(core) as x, zipfile.ZipFile(both) as y:
                extra=set(y.namelist())-set(x.namelist())
                self.assertEqual(extra,{'rumbo/scripts/select_check.py','rumbo/skills/select-discriminating-check/SKILL.md'})
                self.assertEqual({k:x.read(k) for k in x.namelist()},{k:y.read(k) for k in x.namelist()})
                y.extractall(base/'qa')
                self.assertEqual((base/'qa/rumbo/scripts/select_check.py').read_bytes(),(SOURCE/'scripts/select_check.py').read_bytes())
            collision=root/'scripts/select_check.py';collision.parent.mkdir();collision.write_bytes(b'existing')
            before=both.read_bytes()
            with self.assertRaises(ValueError):module.build_overlay(SOURCE,both,[root],include_selector=True)
            self.assertEqual(both.read_bytes(),before);self.assertEqual(collision.read_bytes(),b'existing')
            # This pre-existing optional file does not convert a core-only request into an optional overlay.
            module.build_overlay(SOURCE,core,[root])
    def test_unexpected_or_symlinked_material_never_enters_overlay(self):
        from scripts import package_rehearsal_overlay as module
        for fault in ('extra','symlink'):
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as tmp:
                base=pathlib.Path(tmp);target=base/'out.zip';d=base/'source';shutil.copytree(SOURCE,d)
                if fault=='extra':(d/'unexpected').write_text('not for shipping')
                else:
                    item=d/'scripts/rehearse.py';item.unlink();item.symlink_to(SOURCE/'scripts/rehearse.py')
                with self.assertRaises(ValueError):module.build_overlay(d,target)
                self.assertFalse(target.exists())
