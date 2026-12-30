import json
import tempfile
import unittest
from pathlib import Path
from studio_core import Workspace, records

class LogStudioTests(unittest.TestCase):
    def test_cross_import_filter_correlation_and_atomic_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"one.jsonl";q=Path(d)/"two.jsonl"
            template=lambda i,level,msg: dict(timestamp=f"2026-12-30T12:0{i}:00Z",level=level,host="fixture",message=msg)
            p.write_text("\n".join(json.dumps(x) for x in [template(0,"ERROR","authentication failed"),template(1,"WARN","authentication failed")]))
            q.write_text(json.dumps(template(2,"ERROR","authentication failed")))
            ws=Workspace();r=ws.ingest(dict(paths=[p,q],format="JSONL"));self.assertEqual(r.metrics["Indexed"],3)
            hit=ws.search(dict(query="authentication failed",level="ERROR",source="fixture",start="2026-12-30T11:00:00Z",end="2026-12-30T13:00:00Z"));self.assertEqual(hit.metrics["Matched"],2)
            self.assertEqual(ws.correlation(dict(threshold="3",minutes="5")).rows[0]["events"],3)
            q.write_text('{"timestamp":"invalid","level":"INFO"}')
            with self.assertRaises(ValueError): ws.ingest(dict(paths=[q],format="JSONL"))
            self.assertEqual(ws.total,3)
            ws.db.close()
    def test_windows_csv_and_syslog(self):
        x=list(records("a.csv","CSV",b"timestamp,level,source,message\n2026-12-30T12:00:00Z,INFO,h,ready\n"));self.assertEqual(x[0][1:4],("INFO","h","ready"))
        x=list(records("w.json","Windows JSON",b'[{"Level":2,"TimeCreated":"2026-12-30T12:00:00Z","MachineName":"h","Message":"error"}]'));self.assertEqual(x[0][1],"ERROR")
        x=list(records("s.log","Text / syslog",b"<34>1 2026-12-30T12:00:00Z gateway app - - error\n"));self.assertEqual(x[0][1:3],("CRITICAL","gateway"))
    def test_scale_and_limits(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"logs.jsonl";p.write_text(('{{"level":"INFO","message":"record {}"}}\n').format(0)*10001)
            w=Workspace();r=w.ingest(dict(paths=[p],format="JSONL"));self.assertEqual(r.metrics['Indexed'],10001);self.assertEqual(len(r.rows),10001);w.db.close()
