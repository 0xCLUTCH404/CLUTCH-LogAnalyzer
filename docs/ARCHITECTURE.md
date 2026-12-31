# Architecture

## Data flow

`src/main.py` dispatches text marker counting or `json_events()` parsing. Text is streamed; JSONL requires a top-level allowed level. `hour_counts()` and `day_counts()` share UTC timestamp normalization and group by hour or UTC calendar date.

## Runtime and trust boundaries

Python 3.10+; standard library only. Run from repository root; no package installation for application runtime.

Results are event counts, not incident diagnoses. Logs can contain credentials and identifiers; use sanitized fixtures. Timezone-naive timestamps are rejected in hourly mode; plain text counts markers anywhere on the line.

## Verification

Use a disposable JSONL file with an offset-aware timestamp and ERROR level; check UTC buckets and malformed line rejection without partial JSON. Text mode can be tested with sample.log.

See [technical guide](technical-guide.md) and [security policy](../SECURITY.md).

## Studio workspace (development preview)

Import multiple JSONL, CSV, Windows-event JSON or text/syslog files; inspect severity, source and UTC timelines; search phrases and apply filters; correlate repeated authentication failures and error bursts in fixed UTC windows.

The UI in src/studio_ui.py consumes Operation/Field/Report contracts in studio_common.py. Module-specific analysis is in src/studio_core.py; src/desktop.py preserves the original engine and classic view. Workers return structured results, without executing shell commands.
