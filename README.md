# CLUTCH-LogAnalyzer

Count severity levels in local text logs.

## Usage
```sh
python main.py sample.log
python main.py events.jsonl --format jsonl --min-count 2
python main.py events.jsonl --format jsonl --by-hour
```

Python 3.10 or later. The default text mode counts severity markers anywhere
in the log. JSON Lines mode reads one object per nonblank UTF-8 line and
counts only its top-level `level` field. Supported levels are `DEBUG`, `INFO`,
`WARN`, `WARNING`, `ERROR` and `CRITICAL`, regardless of case.

Malformed input exits with status 2 and produces no partial report. I/O errors
exit with status 1. Run the tests with `python -m unittest -v`.

Hourly reports require a timezone-aware timestamp field such as
2026-01-02T03:01:00Z or 2026-01-01T22:01:00-05:00. Hours are sorted in UTC.
The minimum count applies to each severity independently within each hour.
