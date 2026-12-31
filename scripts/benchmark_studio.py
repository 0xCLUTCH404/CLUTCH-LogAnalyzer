"""Reproducible, entirely synthetic local benchmark; timings vary by host."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import platform
import sqlite3
import tempfile
from time import perf_counter
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from studio_core import MAX_EVENTS, Workspace, sequence_report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=MAX_EVENTS)
    count = parser.parse_args().events
    if not 1 <= count <= MAX_EVENTS:
        parser.error(f"--events must be between 1 and {MAX_EVENTS}")
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "synthetic.jsonl"
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with path.open("w", encoding="utf-8", newline="\n") as out:
            for i in range(count):
                failure = i % 20 == 0
                obj = {"timestamp": (start + timedelta(seconds=i)).isoformat(),
                       "source": f"lab-{i % 40}", "level": "ERROR" if failure else "INFO",
                       "message": "authentication failed" if failure else "synthetic service event"}
                out.write(json.dumps(obj, separators=(",", ":")) + "\n")
        w = Workspace()
        def measure(fn, config):
            before = perf_counter()
            result = fn(config)
            return {"seconds": round(perf_counter() - before, 3), "metrics": result.metrics}
        try:
            result = {"events": count, "bytes": path.stat().st_size,
                      "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
                      "platform": platform.platform(),
                      "ingest": measure(w.ingest, {"paths": [path], "format": "JSONL"}),
                      "fts5": w.fts, "search": measure(w.search, {"query": "authentication failed", "level": "ERROR"}),
                      "sequence": measure(lambda v:sequence_report(w,v), {"first":"authentication failed","second":"synthetic service event","minutes":"5","group":"Different sources"}),
                      "timeline": measure(w.timeline, {"minutes": "60", "level": "All"}),
                      "rolling": measure(w.rolling_correlation, {"rule": "Authentication failures",
                          "group": "Across sources", "threshold": "3", "minutes": "5", "distinct": "2"})}
            print(json.dumps(result, indent=2))
        finally:
            if w.db is not None:
                w.db.close()

if __name__ == "__main__":
    main()
