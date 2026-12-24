# CLUTCH-LogAnalyzer

Count severity levels in local text logs.

## Usage
```sh
python main.py sample.log
python main.py events.jsonl --format jsonl --min-count 2
```

Python 3.10 or later. The default text mode counts severity markers anywhere
in the log. JSON Lines mode reads one object per nonblank UTF-8 line and
counts only its top-level `level` field. Supported levels are `DEBUG`, `INFO`,
`WARN`, `WARNING`, `ERROR` and `CRITICAL`, regardless of case.

Malformed input exits with status 2 and produces no partial report. I/O errors
exit with status 1. Run the tests with `python -m unittest -v`.
