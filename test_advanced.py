import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from studio_core import Workspace,sequence_report
class AdvancedSequenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)/"test.jsonl"
        events=[(0,"A","first secret"),(0,"A","second"),(1,"B","first"),(2,"A","second"),(2,"A","second"),(8,"A","second")]
        p.write_text("\n".join(json.dumps(dict(timestamp=f"2026-01-01T00:0{t}:00Z",source=s,message=m)) for t,s,m in events))
        self.w=Workspace();self.w.ingest(dict(paths=[p],format="JSONL"));self.addCleanup(self.w.db.close)
        self.v=dict(first="FIRST",second="second",minutes="5",group="Same source")
    def test_exact_order_window_and_provenance(self):
        result=sequence_report(self.w,self.v)
        self.assertEqual([(r["first_line"],r["second_line"]) for r in result.rows],[(1,4),(1,5)])
        self.assertNotIn("secret",json.dumps(result.as_dict()))
        self.assertEqual(result.rows[0]["delay_seconds"],120)
    def test_cross_source_and_cap(self):
        with patch("studio_core.MAX_RESULT",1):
            result=sequence_report(self.w,dict(self.v,group="Different sources"))
        self.assertEqual(result.rows[0]["first_source"],"B")
        self.assertEqual(result.metrics["Matched second events"],2)
        self.assertTrue(result.metadata["truncated"])
    def test_reject_invalid_controls(self):
        for v in (dict(first=""),dict(first="second"),dict(minutes="0"),dict(group="Unknown")):
            with self.assertRaises(ValueError):sequence_report(self.w,dict(self.v,**v))
