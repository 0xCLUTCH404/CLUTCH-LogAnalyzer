import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from studio_core import Workspace, records, timestamp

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

    def test_csv_uses_physical_start_line_and_rejects_bad_record(self):
        raw=b'level,message\r\nINFO,"first\r\nsecond"\r\n\r\nWARN,last\r\n'
        result=list(records('same.csv','CSV',raw))
        self.assertEqual([(r[3],r[5]) for r in result],[('first\r\nsecond',2),('last',5)])
        with self.assertRaisesRegex(ValueError,'line 5'):
            list(records('same.csv','CSV',raw.replace(b'WARN,last',b'WARN,last,extra')))
        for value in (0,False,[],{}):
            with self.assertRaises(ValueError):timestamp(value)
        self.assertEqual(timestamp(None),'')

    def test_import_provenance_disambiguates_files_and_keeps_previous_session(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); a=root/'a';b=root/'b';c=root/'c'
            for folder in (a,b,c):folder.mkdir()
            p,q,r=(folder/'events.jsonl' for folder in (a,b,c))
            data=b'{"level":"INFO","message":"private fixture"}\r\n'
            p.write_bytes(data);q.write_bytes(data);r.write_bytes(b'{"level":"WARN","message":"different"}\n')
            w=Workspace()
            try:
                imported=w.ingest(dict(paths=[p,q,r],format='JSONL'))
                result=w.import_provenance({})
                self.assertEqual(result.metrics,{'Files':3,'Bytes':2*len(data)+r.stat().st_size,'Events':3,'Identical-content groups':1})
                self.assertEqual([x['file'] for x in result.rows],['[01] events.jsonl','[02] events.jsonl','[03] events.jsonl'])
                self.assertEqual([x['identical_content'] for x in result.rows],[True,True,False])
                self.assertEqual(result.rows[0]['sha256'],hashlib.sha256(data).hexdigest())
                self.assertEqual({x['file'] for x in imported.rows},{x['file'] for x in result.rows})
                self.assertEqual(len({x['source'] for x in imported.rows}),3)
                self.assertNotIn(str(root),json.dumps(result.as_dict()))
                self.assertNotIn('private fixture',json.dumps(result.as_dict()))
                r.write_bytes(b'{"timestamp":false}')
                with self.assertRaises(ValueError):w.ingest(dict(paths=[r],format='JSONL'))
                self.assertEqual(w.import_provenance({}).rows,result.rows)
                self.assertEqual(w.total,3)
            finally:
                if w.db:w.db.close()
    def test_scale_and_limits(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"logs.jsonl";p.write_text(('{{"level":"INFO","message":"record {}"}}\n').format(0)*10001)
            w=Workspace();r=w.ingest(dict(paths=[p],format="JSONL"));self.assertEqual(r.metrics['Indexed'],10001);self.assertEqual(len(r.rows),10001);w.db.close()

    def test_timeline_pivots_and_cross_boundary_correlation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"rolling.jsonl"
            events=[
                {"timestamp":"2026-12-30T12:04:59Z","source":"a","level":"ERROR","message":"authentication failed"},
                {"timestamp":"2026-12-30T12:05:00Z","source":"b","level":"ERROR","message":"authentication failed"},
                {"timestamp":"2026-12-30T12:05:01Z","source":"a","level":"ERROR","message":"authentication failed"},
                {"timestamp":"2026-12-30T12:05:02Z","source":"a","level":"ERROR","message":"authentication failed"},
                {"source":"a","level":"WARN","message":"undated"},
            ]
            p.write_text("\n".join(json.dumps(x) for x in events))
            w=Workspace();w.ingest(dict(paths=[p],format="JSONL"))
            t=w.timeline(dict(minutes="5",level="All"))
            self.assertEqual(t.metrics["Dated events"],4)
            self.assertEqual(t.metrics["Undated excluded"],1)
            self.assertEqual([x["events"] for x in t.rows],[1,3])
            pivots=w.source_summary({});self.assertEqual(pivots.rows[0]["events"],4)
            fixed=w.correlation(dict(threshold="3",minutes="5"))
            self.assertEqual(fixed.metrics["Signals"],0)
            r=w.rolling_correlation(dict(rule="Authentication failures",group="Per source",threshold="3",minutes="5",distinct="1"))
            self.assertEqual(r.metrics["Signals"],1)
            self.assertEqual(r.rows[0]["trigger_source"],"a")
            across=w.rolling_correlation(dict(rule="Authentication failures",group="Across sources",threshold="3",minutes="5",distinct="2"))
            self.assertEqual(across.metrics["Signals"],1)
            self.assertEqual(across.rows[0]["distinct_sources"],2)
            self.assertEqual(across.rows[0]["trigger_time"],"2026-12-30T12:05:01.000000+00:00")
            w.db.close()
