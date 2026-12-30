"""Indexed, session-local event investigation; no agent or network collection."""
import csv
import io
import re
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from studio_common import Field, Operation, Report, read_local, strict_json

MAX_BYTES = 64 * 1024 * 1024
MAX_EVENTS = 200_000
MAX_RESULT = 20_000
LEVELS = {"DEBUG", "INFO", "WARN", "ERROR", "CRITICAL", "UNKNOWN"}
TEXT_LEVEL = re.compile(r"\b(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL)\b", re.I)
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})")
COLS = ("time", "level", "source", "message", "file", "line")


def timestamp(value):
    if not value:
        return ""
    if not isinstance(value, str):
        raise ValueError("Timestamp must be ISO 8601 text")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError) as exc:
        raise ValueError("Timestamp must include a valid timezone") from exc


def event(obj, filename, line):
    if not isinstance(obj, dict):
        raise ValueError(f"Record {line}: expected an object")
    rawlevel = obj.get("level", obj.get("severity", "UNKNOWN"))
    if isinstance(rawlevel, int) and not isinstance(rawlevel, bool):
        rawlevel = {0:"INFO",1:"CRITICAL",2:"ERROR",3:"WARN",4:"INFO",5:"DEBUG"}.get(rawlevel,"UNKNOWN")
    level = str(rawlevel).upper().replace("WARNING", "WARN")
    if level not in LEVELS:
        level = "UNKNOWN"
    source = obj.get("source", obj.get("host", obj.get("MachineName", filename)))
    msg = obj.get("message", obj.get("Message", ""))
    if not isinstance(source,str) or not isinstance(msg,str) or len(source)>250 or len(msg)>8192:
        raise ValueError(f"Record {line}: invalid or oversized source/message")
    # Store only normalized fields, not arbitrary event objects or credentials fields.
    return (timestamp(obj.get("timestamp",obj.get("TimeCreated",""))),level,source,msg,filename,line)


def records(path, fmt, data):
    name = Path(path).name
    raw = data.decode("utf-8-sig", errors="strict")
    if fmt == "CSV":
        reader = csv.DictReader(io.StringIO(raw, newline=""), strict=True)
        fields = reader.fieldnames or []
        if len(fields)!=len(set(fields)) or not {"message","level"} <= set(fields):
            raise ValueError("CSV requires distinct message and level columns")
        for i,obj in enumerate(reader,2):
            if None in obj or any(v is None for v in obj.values()):
                raise ValueError(f"CSV record {i}: inconsistent fields")
            yield event(obj,name,i)
    elif fmt == "Windows JSON":
        events = strict_json(raw)
        if not isinstance(events,list):
            raise ValueError("Windows JSON expects an array of normalized events")
        for i,obj in enumerate(events,1):
            if isinstance(obj,dict):
                obj = dict(obj, level=obj.get("Level",obj.get("level","UNKNOWN")))
            yield event(obj,name,i)
    elif fmt == "JSONL":
        for i,line in enumerate(io.StringIO(raw),1):
            if line.strip():
                if len(line)>32768:
                    raise ValueError(f"Line {i}: oversized JSON record")
                yield event(strict_json(line),name,i)
    elif fmt == "Text / syslog":
        for i,line in enumerate(io.StringIO(raw),1):
            line=line.rstrip("\r\n")
            if not line.strip(): continue
            grade=TEXT_LEVEL.search(line); stamp=STAMP.search(line)
            # RFC 5424 PRI severity and hostname, if present.
            syslog=re.match(r"^<(\d{1,3})>1 (\S+) (\S+) ",line)
            level = grade.group(1) if grade else "UNKNOWN"
            source = name
            if syslog and 0<=int(syslog.group(1))<=191:
                level=["CRITICAL","CRITICAL","CRITICAL","ERROR","WARN","INFO","INFO","DEBUG"][int(syslog.group(1))%8]
                source=syslog.group(3)
            yield event({"timestamp":stamp.group() if stamp else "", "level":level,"source":source,"message":line},name,i)
    else:
        raise ValueError("Unsupported input format")


class Workspace:
    def __init__(self):
        self.db = None
        self.fts = False
        self.total = 0

    def ingest(self, v):
        paths=v["paths"]
        if not paths or len(paths)>20:
            raise ValueError("Select one to twenty input files")
        conn=sqlite3.connect(":memory:",check_same_thread=False)
        conn.row_factory=sqlite3.Row
        count=total_bytes=0
        try:
            conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,time TEXT,level TEXT,source TEXT,message TEXT,file TEXT,line INTEGER)")
            for path in paths:
                data=read_local(path,MAX_BYTES-total_bytes)
                total_bytes+=len(data)
                for record in records(path,v["format"],data):
                    count+=1
                    if count>MAX_EVENTS:
                        raise ValueError(f"Import exceeds {MAX_EVENTS:,} events; previous session retained")
                    conn.execute("INSERT INTO events(time,level,source,message,file,line) VALUES(?,?,?,?,?,?)",record)
            conn.execute("CREATE INDEX event_level_time ON events(level,time)")
            conn.execute("CREATE INDEX event_source_time ON events(source,time)")
            fts=True
            try:
                conn.execute("CREATE VIRTUAL TABLE search_idx USING fts5(message,source,content='events',content_rowid='id')")
                conn.execute("INSERT INTO search_idx(search_idx) VALUES ('rebuild')")
            except sqlite3.OperationalError:
                fts=False
            conn.commit()
        except BaseException:
            conn.close()
            raise
        if self.db: self.db.close()
        self.db,self.fts,self.total=conn,fts,count
        return self.search({"query":"","level":"All","source":"","start":"","end":""})

    def require(self):
        if self.db is None:
            raise ValueError("Import an event dataset first")
        return self.db

    def search(self,v):
        db=self.require()
        clauses=[]; params=[]
        q=v.get("query","").strip()
        if len(q)>300: raise ValueError("Search query is too long")
        if q:
            if self.fts:
                clauses.append("id IN (SELECT rowid FROM search_idx WHERE search_idx MATCH ?)")
                params.append('"'+q.replace('"','""')+'"')
            else:
                clauses.append("(instr(lower(message),lower(?))>0 OR instr(lower(source),lower(?))>0)")
                params.extend([q,q])
        if v.get("level") not in (None,"All",""):
            if v["level"] not in LEVELS: raise ValueError("Invalid severity")
            clauses.append("level=?");params.append(v["level"])
        if v.get("source"):
            clauses.append("source=?");params.append(v["source"])
        start=timestamp(v.get("start",""));end=timestamp(v.get("end",""))
        if start and end and start>end: raise ValueError("Start must precede end")
        for op,value in ((">=",start),("<=",end)):
            if value: clauses.append("time<>'' AND time"+op+"?");params.append(value)
        where=" WHERE "+" AND ".join(clauses) if clauses else ""
        counts=dict(db.execute("SELECT level,count(*) FROM events"+where+" GROUP BY level",params).fetchall())
        matched=sum(counts.values())
        rows=[dict(r) for r in db.execute("SELECT time,level,source,message,file,line FROM events"+where+" ORDER BY time DESC,id DESC LIMIT ?",[*params,MAX_RESULT])]
        return Report("Event search",COLS,rows,{"Indexed":self.total,"Matched":matched,"Displayed":len(rows),"Errors":counts.get("ERROR",0)+counts.get("CRITICAL",0)},counts,["Session-only index; source data is not uploaded or persisted. Export holds displayed rows only; messages may contain sensitive information.","FTS5 phrase search" if self.fts else "Literal substring fallback","Result cap: 20,000 matching rows; narrow filters for larger results."],metadata={"matched":matched,"truncated":matched>len(rows)})

    def correlation(self,v):
        db=self.require(); threshold=int(v["threshold"]); window=int(v["minutes"])
        if not 2<=threshold<=1000 or not 1<=window<=60: raise ValueError("Threshold 2–1000; interval 1–60 minutes")
        buckets={}
        for t,level,source,msg in db.execute("SELECT time,level,source,message FROM events WHERE time<>'' ORDER BY time"):
            category="error burst" if level in ("ERROR","CRITICAL") else None
            lower=msg.casefold()
            if "authentication failed" in lower or "failed login" in lower or "invalid password" in lower: category="authentication failures"
            if not category: continue
            dt=datetime.fromisoformat(t); start=int(dt.timestamp())//(window*60)*(window*60)
            key=(source,category,start)
            buckets[key]=buckets.get(key,0)+1
        rows=[{"time":datetime.fromtimestamp(start,timezone.utc).isoformat(),"source":src,"signal":signal,"events":n} for (src,signal,start),n in sorted(buckets.items(),key=lambda x:(-x[1],x[0])) if n>=threshold]
        return Report("Correlated event windows",("time","source","signal","events"),rows[:MAX_RESULT],{"Signals":len(rows),"Window (min)":window,"Threshold":threshold},dict(Counter(r["signal"] for r in rows)),["Fixed UTC windows grouped by source: a detection signal is not proof of compromise. Undated log records are excluded."],metadata={"truncated":len(rows)>MAX_RESULT})


def operations(_backend=None):
    w=Workspace()
    return [Operation("Import event dataset","Index multiple local files in an isolated session (up to 64 MiB total / 200,000 events).",(Field("paths","Log files","files"),Field("format","Format","choice","JSONL",("JSONL","CSV","Windows JSON","Text / syslog"))),w.ingest),Operation("Search & explore","Search indexed messages, filter by severity, source and UTC time; inspect individual evidence rows.",(Field("query","Search phrase",optional=True),Field("level","Severity","choice","All",("All","DEBUG","INFO","WARN","ERROR","CRITICAL","UNKNOWN")),Field("source","Exact source",optional=True),Field("start","From ISO 8601",optional=True),Field("end","To ISO 8601",optional=True)),w.search),Operation("Correlate activity","Group related error and failed-authentication events into fixed UTC windows.",(Field("minutes","Window in minutes",default="5"),Field("threshold","Minimum events",default="3")),w.correlation)]
