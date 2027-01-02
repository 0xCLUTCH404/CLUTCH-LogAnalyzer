"""Indexed, session-local event investigation; no agent or network collection."""
import csv
import hashlib
import io
import re
import sqlite3
from collections import Counter, deque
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
    if value is None or value == "":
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
    source = obj.get("source", obj.get("host", obj.get("MachineName", filename[:250])))
    msg = obj.get("message", obj.get("Message", ""))
    if not isinstance(source,str) or not isinstance(msg,str) or len(source)>250 or len(msg)>8192:
        raise ValueError(f"Record {line}: invalid or oversized source/message")
    # Store only normalized fields, not arbitrary event objects or credentials fields.
    return (timestamp(obj.get("timestamp",obj.get("TimeCreated",""))),level,source,msg,filename,line)


def records(path, fmt, data, file_label=None):
    name = Path(path).name if file_label is None else file_label
    raw = data.decode("utf-8-sig", errors="strict")
    if fmt == "CSV":
        reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
        try:
            fields = next(reader, [])
        except csv.Error as exc:
            raise ValueError("Invalid CSV header") from exc
        if len(fields)!=len(set(fields)) or not {"message","level"} <= set(fields):
            raise ValueError("CSV requires distinct message and level columns")
        while True:
            # csv.reader.line_num counts physical lines, including quoted multiline fields.
            start = reader.line_num + 1
            try:
                values = next(reader)
            except StopIteration:
                break
            except csv.Error as exc:
                raise ValueError(f"CSV line {start}: malformed record") from exc
            if not values:
                continue
            if len(values) != len(fields):
                raise ValueError(f"CSV line {start}: inconsistent fields")
            yield event(dict(zip(fields, values)), name, start)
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
            source = name[:250]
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
        self.inputs = []

    def ingest(self, v):
        paths=v["paths"]
        if not paths or len(paths)>20:
            raise ValueError("Select one to twenty input files")
        conn=sqlite3.connect(":memory:",check_same_thread=False)
        conn.row_factory=sqlite3.Row
        count=total_bytes=0
        inputs=[]
        try:
            conn.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,time TEXT,level TEXT,source TEXT,message TEXT,file TEXT,line INTEGER)")
            for index,path in enumerate(paths,1):
                data=read_local(path,MAX_BYTES-total_bytes)
                total_bytes+=len(data)
                label=f"[{index:02d}] {Path(path).name}"
                digest=hashlib.sha256(data).hexdigest()
                before=count
                for record in records(path,v["format"],data,file_label=label):
                    count+=1
                    if count>MAX_EVENTS:
                        raise ValueError(f"Import exceeds {MAX_EVENTS:,} events; previous session retained")
                    conn.execute("INSERT INTO events(time,level,source,message,file,line) VALUES(?,?,?,?,?,?)",record)
                inputs.append(dict(file=label,sha256=digest,bytes=len(data),events=count-before,format=v["format"]))
            conn.execute("CREATE INDEX event_time_id ON events(time,id)")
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
        self.db,self.fts,self.total,self.inputs=conn,fts,count,inputs
        return self.search({"query":"","level":"All","source":"","start":"","end":""})

    def require(self):
        if self.db is None:
            raise ValueError("Import an event dataset first")
        return self.db

    def import_provenance(self, _v):
        self.require()
        digests=Counter(item["sha256"] for item in self.inputs)
        rows=[dict(item,identical_content=digests[item["sha256"]]>1) for item in self.inputs]
        return Report("Imported evidence provenance",("file","sha256","bytes","events","format","identical_content"),rows,
            {"Files":len(rows),"Bytes":sum(r["bytes"] for r in rows),"Events":self.total,
             "Identical-content groups":sum(n>1 for n in digests.values())},
            notes=["SHA-256 covers the exact bytes read during successful import, not a later file revision. Labels are session-local input ordinals plus basenames; absolute paths and raw messages are excluded. Identical content is flagged, not deduplicated; repeated snapshots may inflate counts. Preserve originals independently. File hashes are not proof of authenticity.",
                   "For CSV, line references identify the first physical line of each record. Windows JSON uses one-based array positions; JSONL and text use line numbers. Export this manifest separately to associate evidence labels with hashes."],
            metadata={"provenance_version":"log-import/v1","session_local":True})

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
        return Report("Event search",COLS,rows,{"Indexed":self.total,"Matched":matched,"Displayed":len(rows),"Errors":counts.get("ERROR",0)+counts.get("CRITICAL",0)},counts,["Session-only index; source data is not uploaded or persisted. Export holds displayed rows only; messages may contain sensitive information. File labels refer to Import provenance; an unspecified source uses its file label instead of an authenticated asset identity.","FTS5 phrase search" if self.fts else "Literal substring fallback","Result cap: 20,000 matching rows; narrow filters for larger results."],metadata={"matched":matched,"truncated":matched>len(rows)})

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

    def timeline(self, v):
        """UTC buckets across all selected events, not just displayed search rows."""
        db = self.require()
        minutes = int(v["minutes"])
        if minutes not in (1, 5, 15, 60):
            raise ValueError("Timeline interval must be 1, 5, 15 or 60 minutes")
        start, end = timestamp(v.get("start", "")), timestamp(v.get("end", ""))
        if start and end and start > end:
            raise ValueError("Start must precede end")
        clauses, params = [], []
        if v.get("source"):
            clauses.append("source=?")
            params.append(v["source"])
        severity = v.get("level", "All")
        if severity != "All":
            if severity not in LEVELS:
                raise ValueError("Invalid severity")
            clauses.append("level=?")
            params.append(severity)
        base = " WHERE " + " AND ".join(clauses) if clauses else ""
        undated = db.execute("SELECT COUNT(*) FROM events" + base + (" AND " if base else " WHERE ") + "time=''", params).fetchone()[0]
        clauses.append("time<>''")
        for op, val in ((">=", start), ("<=", end)):
            if val:
                clauses.append("time" + op + "?")
                params.append(val)
        buckets = {}
        for t, level, source in db.execute("SELECT time,level,source FROM events WHERE " + " AND ".join(clauses), params):
            sec = int(datetime.fromisoformat(t).timestamp() // (minutes * 60)) * (minutes * 60)
            counts, sources = buckets.setdefault(sec, (Counter(), set()))
            counts[level] += 1
            sources.add(source)
        rows = [{"utc": datetime.fromtimestamp(sec, timezone.utc).isoformat(),
                 "events": sum(c.values()), "errors": c["ERROR"] + c["CRITICAL"],
                 "warnings": c["WARN"], "sources": len(src)}
                for sec, (c, src) in sorted(buckets.items())]
        peak = max((x["events"] for x in rows), default=0)
        chart = {r["utc"][0:16]: r["events"] for r in sorted(rows, key=lambda x: -x["events"])[:6]}
        return Report("UTC event timeline", ("utc", "events", "errors", "warnings", "sources"), rows[:MAX_RESULT],
                      {"Dated events": sum(r["events"] for r in rows), "Undated excluded": undated,
                       "Buckets": len(rows), "Peak events": peak}, chart,
                      ["Buckets use UTC and only include periods with observed events. Undated count is measured before the time filter. Chart shows the six busiest buckets."],
                      metadata={"bucket_minutes": minutes, "truncated": len(rows) > MAX_RESULT})

    def source_summary(self, v):
        db = self.require()
        rows = []
        for source, count, errors, warns, first, last in db.execute(
            "SELECT source, count(*),sum(level IN ('ERROR','CRITICAL')),sum(level='WARN'),"
            "min(nullif(time,'')),max(nullif(time,'')) FROM events GROUP BY source ORDER BY count(*) DESC,source"
        ):
            rows.append({"source": source, "events": count, "errors": errors, "warnings": warns,
                         "error_percent": round(errors * 100 / count, 2), "first_utc": first, "last_utc": last})
        return Report("Source investigation pivots", ("source", "events", "errors", "warnings", "error_percent", "first_utc", "last_utc"),
                      rows[:MAX_RESULT], {"Sources": len(rows), "Events": sum(r["events"] for r in rows),
                                         "Errors": sum(r["errors"] for r in rows)},
                      {r["source"]: r["events"] for r in rows[:6]},
                      ["Sources are normalized input labels, not authenticated asset identity. Select a source and use Search & explore to drill into raw events. All events are counted; undated events do not set time bounds."],
                      metadata={"truncated": len(rows) > MAX_RESULT})

    def rolling_correlation(self, v):
        db = self.require()
        rule = v["rule"]
        if rule not in ("Authentication failures", "Error severity"):
            raise ValueError("Invalid signal rule")
        group = v["group"]
        if group not in ("Per source", "Across sources"):
            raise ValueError("Invalid grouping")
        threshold, minutes, distinct = int(v["threshold"]), int(v["minutes"]), int(v["distinct"])
        if not 2 <= threshold <= 1000 or not 1 <= minutes <= 60 or not 1 <= distinct <= threshold:
            raise ValueError("Threshold 2–1000; interval 1–60; distinct sources 1–threshold")
        if group == "Per source" and distinct != 1:
            raise ValueError("Per-source grouping requires one distinct source")
        queues, active, rows = {}, set(), []
        eligible = signals = 0
        for stamp, level, src, message, file, line in db.execute(
                "SELECT time,level,source,message,file,line FROM events WHERE time<>'' ORDER BY time,id"):
            match = level in ("ERROR", "CRITICAL") if rule == "Error severity" else any(
                phrase in message.casefold() for phrase in ("authentication failed", "failed login", "invalid password"))
            if not match:
                continue
            eligible += 1
            dt = datetime.fromisoformat(stamp).timestamp()
            key = src if group == "Per source" else "All observed sources"
            q, src_count = queues.setdefault(key, (deque(), Counter()))
            while q and dt - q[0][0] > minutes * 60:
                old = q.popleft()
                src_count[old[2]] -= 1
                if not src_count[old[2]]:
                    del src_count[old[2]]
            if len(q) < threshold or len(src_count) < distinct:
                active.discard(key)
            q.append((dt, stamp, src))
            src_count[src] += 1
            if len(q) >= threshold and len(src_count) >= distinct and key not in active:
                active.add(key)
                signals += 1
                if len(rows) < MAX_RESULT:
                    rows.append({"window_start": q[0][1], "trigger_time": stamp, "group": key,
                                 "events": len(q), "distinct_sources": len(src_count), "trigger_source": src,
                                 "file": file, "line": line})
        return Report("Rolling correlation signals", ("window_start", "trigger_time", "group", "events", "distinct_sources", "trigger_source", "file", "line"),
                      rows, {"Eligible events": eligible, "Signals": signals, "Threshold": threshold, "Window (min)": minutes},
                      {rule: signals},
                      ["Rolling windows cross fixed UTC bucket boundaries. One signal is emitted on each threshold crossing; continuing activity is suppressed until counts fall below the threshold. Cross-source clustering is temporal co-occurrence, not evidence of a shared attacker or incident."],
                      metadata={"truncated": signals > len(rows), "grouping": group, "min_distinct_sources": distinct})


def sequence_report(workspace, v):
    """Match each B to the latest eligible strictly earlier A."""
    from itertools import groupby
    db = workspace.require()
    first, second = (v[k].strip().casefold() for k in ("first", "second"))
    window = int(v["minutes"])
    group = v["group"]
    if not first or not second or first == second or max(len(first),len(second)) > 120 or not 1 <= window <= 60 or group not in ("Same source","Different sources"):
        raise ValueError("Provide two distinct phrases (1–120 chars), grouping, and a 1–60 minute interval")
    recent, leaders, rows, matched = {}, [], [], 0
    cursor = db.execute("SELECT id,time,source,message,file,line FROM events WHERE time<>'' ORDER BY time,id")
    for time, events in groupby(cursor, key=lambda x:x["time"]):
        now = datetime.fromisoformat(time)
        pending = {}
        for event in events:
            src, msg = event["source"], event["message"].casefold()
            if second in msg:
                previous = recent.get(src) if group == "Same source" else next((x for x in leaders if x["source"] != src),None)
                if previous is not None:
                    delay = (now-datetime.fromisoformat(previous["time"])).total_seconds()
                    if delay <= 60*window:
                        matched += 1
                        if len(rows) < MAX_RESULT:
                            rows.append(dict(first_time=previous["time"],second_time=time,first_source=previous["source"],second_source=src,
                                first_file=previous["file"],first_line=previous["line"],first_id=previous["id"],
                                second_file=event["file"],second_line=event["line"],second_id=event["id"],delay_seconds=delay))
            if first in msg:
                pending[src] = event
        # Same-timestamp events cannot form a sequence; retain at most two global distinct sources.
        for src, event in pending.items():
            recent[src] = event
            leaders = sorted([x for x in leaders if x["source"] != src]+[event],key=lambda x:(x["time"],x["id"]),reverse=True)[:2]
    columns=("first_time","second_time","first_source","second_source","first_file","first_line","first_id","second_file","second_line","second_id","delay_seconds")
    return Report("Ordered event sequence correlation",columns,rows,{"Matched second events":matched,"Displayed":len(rows),"Window (min)":window},
        notes=["Literal case-insensitive phrases. One latest eligible earlier event per matching second event; ties in timestamp are excluded. Event IDs are session-local; source labels are unverified. A sequence does not prove a shared actor. Raw messages are not exported."],
        metadata={"matched":matched,"truncated":matched>len(rows),"grouping":group})


def operations(_backend=None):
    w=Workspace()
    return [Operation("Import event dataset","Index multiple local files in an isolated session (up to 64 MiB total / 200,000 events).",(Field("paths","Log files","files"),Field("format","Format","choice","JSONL",("JSONL","CSV","Windows JSON","Text / syslog"))),w.ingest),Operation("Search & explore","Search indexed messages, filter by severity, source and UTC time; inspect individual evidence rows.",(Field("query","Search phrase",optional=True),Field("level","Severity","choice","All",("All","DEBUG","INFO","WARN","ERROR","CRITICAL","UNKNOWN")),Field("source","Exact source",optional=True),Field("start","From ISO 8601",optional=True),Field("end","To ISO 8601",optional=True)),w.search),Operation("Correlate activity","Group related error and failed-authentication events into fixed UTC windows.",(Field("minutes","Window in minutes",default="5"),Field("threshold","Minimum events",default="3")),w.correlation),Operation("Timeline & trends","Review UTC event volume and errors across a selected interval.",(Field("minutes","Bucket (minutes)","choice","5",("1","5","15","60")),Field("level","Severity","choice","All",("All","DEBUG","INFO","WARN","ERROR","CRITICAL","UNKNOWN")),Field("source","Exact source",optional=True),Field("start","Start UTC",optional=True),Field("end","End UTC",optional=True)),w.timeline),Operation("Source pivots","Compare volume, errors, warnings and time bounds for every source.",(),w.source_summary),Operation("Rolling correlation","Detect threshold crossings across UTC bucket boundaries, per source or across observed sources.",(Field("rule","Signal rule","choice","Authentication failures",("Authentication failures","Error severity")),Field("group","Grouping","choice","Per source",("Per source","Across sources")),Field("threshold","Event threshold",default="3"),Field("minutes","Interval in minutes",default="5"),Field("distinct","Minimum distinct sources",default="1")),w.rolling_correlation), Operation("Ordered event sequences","Correlate two literal event signals in strict UTC order, with evidence references.",(Field("first","First message phrase"),Field("second","Second message phrase"),Field("minutes","Maximum minutes",default="5"),Field("group","Grouping","choice","Same source",("Same source","Different sources"))),lambda v:sequence_report(w,v)), Operation("Import provenance","Review input labels, SHA-256 fingerprints, event counts and repeated content.",(),w.import_provenance)]
