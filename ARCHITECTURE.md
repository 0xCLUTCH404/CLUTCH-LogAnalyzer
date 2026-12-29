# Architecture

## Data flow

`main.py` dispatches text marker counting or `json_events()` parsing. Text is streamed; JSONL requires a top-level allowed level. `hour_counts()` and `day_counts()` share UTC timestamp normalization and group by hour or UTC calendar date.

## Runtime and trust boundaries

Python 3.10+; standard library only. Run from repository root; no package installation for application runtime.

Results are event counts, not incident diagnoses. Logs can contain credentials and identifiers; use sanitized fixtures. Timezone-naive timestamps are rejected in hourly mode; plain text counts markers anywhere on the line.

## Verification

Use a disposable JSONL file with an offset-aware timestamp and ERROR level; check UTC buckets and malformed line rejection without partial JSON. Text mode can be tested with sample.log.

See [technical guide](docs/technical-guide.md) and [security policy](SECURITY.md).
