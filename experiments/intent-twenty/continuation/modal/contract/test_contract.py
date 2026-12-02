"""Unit checks plus end-to-end preservation and damaged-receipt accounting."""
import argparse
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from normalize_v2 import normalize,read_roster,validate_roster
from replay_v2 import run

EXPECTED={key:{"n_turns":3} for key in ("a","b")}

def entry(rid,verdict="OK",turns=None):
    return json.dumps({"id":rid,"verdict":verdict,"turns":[1] if turns is None else turns}).encode()

def parse(lines):
    rows,events=normalize(b"\n".join(lines),EXPECTED)
    return {r["id"]:r["verdict"] for r in rows},[e["issue"] for e in events]


class Rules(unittest.TestCase):
    def test_invalid_json_and_missing(self):
        rows,events=parse([b'{"id":"a",',entry("b")])
        self.assertEqual(rows,{"a":None,"b":"OK"})
        self.assertCountEqual(events,["malformed_json_unassigned","missing_id"])

    def test_unknown_id_cannot_take_missing_response(self):
        rows,events=parse([entry("z"),entry("b")])
        self.assertIsNone(rows["a"])
        self.assertCountEqual(events,["unknown_or_wrong_desk_id","missing_id"])

    def test_duplicate_and_missing(self):
        rows,events=parse([entry("a"),entry("a","ERROR")])
        self.assertEqual(rows,{"a":None,"b":None})
        self.assertCountEqual(events,["duplicate_id","missing_id"])

    def test_duplicate_including_invalid_object(self):
        rows,events=parse([entry("a"),b'{"id":"a","verdict":"OK"}',entry("b")])
        self.assertEqual(rows,{"a":None,"b":"OK"})
        self.assertCountEqual(events,["malformed_assigned_record","duplicate_id"])

    def test_ambiguous_attribution_does_not_guess(self):
        rows,events=parse([b'{"id":"a","id":"b","verdict":"ERROR","turns":[]}',entry("a")])
        self.assertEqual(rows,{"a":"OK","b":None})
        self.assertCountEqual(events,["ambiguous_or_missing_id","missing_id"])

    def test_stray_input_does_not_erase_complete_assigned_answers(self):
        rows,events=parse([entry("a"),entry("b"),entry("elsewhere"),b'junk'])
        self.assertEqual(rows,{"a":"OK","b":"OK"})
        self.assertCountEqual(events,["unknown_or_wrong_desk_id","malformed_json_unassigned"])

    def test_nonstandard_numbers_are_malformed_json(self):
        for number in (b"NaN",b"Infinity",b"-Infinity"):
            extra=b'{"id":"a","verdict":"OK","turns":['+number+b']}'
            rows,events=parse([entry("a"),entry("b"),extra])
            self.assertEqual(rows,{"a":"OK","b":"OK"})
            self.assertEqual(events,["malformed_json_unassigned"])

    def test_invalid_shapes_are_incorrect(self):
        bad=[entry("a",turns=[0]),entry("a",turns=[True]),entry("a",turns=[1,2,2,3]),
             b'{"id":"a","verdict":"OK","turns":{}}',b'{"id":"a","verdict":"ERROR","turns":[],"extra":"x"}']
        for row in bad:
            with self.subTest(row=row):
                preds,issues=parse([row,entry("b")])
                self.assertEqual(preds,{"a":None,"b":"OK"})
                self.assertIn("malformed_assigned_record",issues)

    def test_missing_desk(self):
        rows,events=normalize(None,EXPECTED)
        self.assertTrue(all(r["verdict"] is None for r in rows))
        self.assertEqual(len(events),3)

    def test_ambiguous_roster_fails_before_scoring(self):
        item={"case":"same","arm":"ordinary","desk":"d","position":1}
        with self.assertRaises(ValueError): validate_roster({"a":item,"b":dict(item,position=2)})
        with self.assertRaises(ValueError): validate_roster({"a":item,"b":dict(item,case="other")})
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"roster.json"
            path.write_text('{"x":{},"x":{}}')
            with self.assertRaises(ValueError): read_roster(path)


def integration(modal,source):
    result,audit,raw=run(modal,source)
    assert raw==(modal/"results.json").read_bytes()
    assert len(result["observations"])==54 and not any(r["issues"] for r in audit.values())
    with tempfile.TemporaryDirectory() as tmp:
        receipts=Path(tmp)/"first"
        shutil.copytree(modal/"first",receipts)
        path=receipts/"desk-01.jsonl"
        original=path.read_bytes().splitlines()
        ids=[json.loads(x)["id"] for x in original]
        other_id=json.loads((receipts/"desk-02.jsonl").read_bytes().splitlines()[0])["id"]
        # Replace five assigned judgments. Stray/wrong-desk entries cannot fill them.
        altered=[b'{"id":',entry("unknown"),original[2],original[2],
                 b'{"id":"'+ids[3].encode()+b'","id":"'+ids[4].encode()+b'","verdict":"OK","turns":[]}',
                 entry(other_id),*original[5:]]
        path.unlink()
        path.write_bytes(b"\n".join(altered)+b"\n")
        changed,diagnostics,_=run(modal,source,receipts)
        bad={r["reader_id"] for r in changed["observations"] if r["endpoint"]=="invalid"}
        assert bad==set(ids[:5]),bad
        before={r["reader_id"]:r for r in result["observations"]}
        assert all(r==before[r["reader_id"]] for r in changed["observations"] if r["reader_id"] not in bad)
        print(f"Archived scores byte-identical for 54 judgments. Damaged fixture: {len(bad)} invalid, 49 observations unchanged.")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--modal",type=Path)
    parser.add_argument("--source",type=Path)
    args=parser.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Rules))
    if not result.wasSuccessful():
        sys.exit(1)
    if args.modal is not None and args.source is not None:
        integration(args.modal,args.source)
