"""Offline regression fixtures for the repository report/runner; no paid or live model."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'scripts/eval_summary.py'


def row(case, index, grades=None, **fields):
    return dict(case=str(case), run=index, turns=0, cost=0, blocks=[], naming_ids=[], failure=None,
                graders=grades, **fields)


def write(folder, rows):
    folder.mkdir(exist_ok=True, parents=True)
    (folder/'summary.json').write_text(json.dumps(dict(sessions=rows)))


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = {**os.environ, 'HOME': str(self.root)}

    def cli(self, script, *args, status=0):
        result = subprocess.run([sys.executable, str(script), *map(str,args)], capture_output=True, text=True,
                                env=self.env, cwd=self.root, timeout=10)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout

    def test_coverage_separates_denominators_and_missing_scope(self):
        one,two=self.root/'one', self.root/'two'
        pin = dict(rubric_text_sha256='a'*64,kind='llm',requested_judge='j')
        a,b='A/identical','B/identical'
        rows=[row(a,1,{'g':'PASS','e':'ERROR','m':'MISSING','s':'SKIPPED','p':'TYPO'},
                  grader_scopes={'g':pin,'e':None,'m':'not a pin','p':{'bad':'pin'}}),row(a,2,None),
              row(b,3,{}),row(a,4,{'g':'FAIL'})]
        rows[-1]['failure']='interrupted'
        write(one,rows)
        write(two,[row(a,1,{'g':'FAIL'},grader_scopes={'g':{**pin,'requested_judge':'k'}})])
        report=self.cli(REPORT,'armA='+str(one),'armA='+str(one),'armB='+str(two),'--coverage')
        self.assertIn('3 recorded rows; 1 incomplete; 1 without grader outputs among 2 complete rows',report)
        self.assertIn('armA | identical [case path ',report)
        self.assertNotIn('B/identical',report)
        self.assertNotIn('A/identical',report)
        self.assertIn('g: PASS 1, FAIL 0;',report)
        self.assertIn('g: PASS 0, FAIL 1;',report)
        self.assertIn('MIXED; do not pool as one rule',report)
        self.assertIn('not emitted on 1 complete rows',report)
        self.assertIn('other 1',report)
        self.assertIn('Repeated summary under armA counted only once',report)
        self.assertIn('Rows from different arms are not paired',report)
        self.assertIn('not all launches',report)
        self.assertIn('not independent', self.cli(REPORT,'--coverage','a='+str(one),'b='+str(one)))
        empty = self.root/'empty'; write(empty,[])
        no_rows=self.cli(REPORT,'--coverage','a='+str(one),'empty='+str(empty))
        self.assertIn('empty: 0 recorded session rows',no_rows)
        self.assertIn('requested judge=j',report)
        self.assertIn('requested judge=k',report)
        self.cli(REPORT,'--coverage',status=2)

    def test_distinct_batches_remain_distinct_and_unavailable_is_not_zero(self):
        a,b=self.root/'a',self.root/'b'
        write(a,[row('path/north/release',1,{'ok':'PASS'})])
        write(b,[row('path/south/release',1,{'ok':'PASS'})])
        both=self.cli(REPORT,'--coverage','pool='+str(a),'pool='+str(b))
        self.assertEqual(2,both.count('ok: PASS 1, FAIL 0'))
        alias=self.root/'alias'; alias.mkdir(); os.link(a/'summary.json',alias/'summary.json')
        same=self.cli(REPORT,'--coverage','pool='+str(a),'pool='+str(alias))
        self.assertIn('pool: 1 recorded session rows',same)
        self.assertIn('counted only once',same)
        # File is unreadable as JSON; a different accessible input still reports.
        c=self.root/'c';c.mkdir();(c/'summary.json').write_text('{"sessions": [')
        missing=self.cli(REPORT,'--coverage','seen='+str(a),'broken='+str(c), status=2)
        self.assertIn('broken: summary unavailable or invalid (JSONDecodeError)',missing)
        self.assertIn('total unknown',missing)
        self.assertIn('ok: PASS 1',missing)
        for malformed in ([], "", False, 0):
            write(c,[row('case',1,malformed)])
            invalid=self.cli(REPORT,'--coverage','seen='+str(a),'broken='+str(c),status=2)
            self.assertIn('summary unavailable or invalid (ValueError)',invalid)
            self.assertIn('ok: PASS 1',invalid)
        self.assertIn('distinct execution is not verified',both)


if __name__ == '__main__':
    unittest.main()
