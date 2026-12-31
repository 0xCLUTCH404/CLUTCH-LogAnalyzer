# Technical guide

## Prerequisites

Python 3.10+; standard library only. Run from repository root; no package installation for application runtime.

## Reproducible example

```sh
python src/main.py examples/sample.log
python src/main.py events.jsonl --format jsonl --by-hour --level ERROR
```

Use a disposable JSONL file with an offset-aware timestamp and ERROR level; check UTC buckets and malformed line rejection without partial JSON. Text mode can be tested with sample.log.

## Validation and CI

```sh
python -m unittest discover -v
python -m compileall -q src/main.py
python src/main.py --help
```

CI runs on Python 3.10 and 3.12, checks syntax, unit tests and CLI startup, and uses Ruff and Bandit for a focused static check. Bandit gates high severity findings with at least medium confidence; this does not establish that lower-severity findings are absent. No third-party Python runtime dependencies are declared.

## Operational limitations

Results are event counts, not incident diagnoses. Logs can contain credentials and identifiers; use sanitized fixtures. Timezone-naive timestamps are rejected in hourly mode; plain text counts markers anywhere on the line.

See [architecture](ARCHITECTURE.md), [security](../SECURITY.md) and [contribution workflow](../CONTRIBUTING.md).
