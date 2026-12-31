# Changelog

## 30 December 2026 — current Studio preview

- Import multiple JSONL, CSV, Windows-event JSON or text/syslog files; inspect severity, source and UTC timelines; search phrases and apply filters; correlate repeated authentication failures and error bursts in fixed UTC windows.
- Added regression checks and an operator guide.
- Added a self-contained printable HTML report export with explicit display limits and escaped evidence.
- Added UTC timelines, source pivots, threshold-crossing rolling correlation, and a reproducible 200,000-event synthetic benchmark.

## Earlier development

- Add UTC daily grouping for JSON Lines, including stdin and severity filters.

- Support standard input for text and JSON Lines log analysis, including UTC hourly reports.

- Document the current architecture, contribution workflow, security boundaries and verification procedure.
- Strengthen automated validation and track dependency updates.

- Normalize fractional seconds for Python 3.10 compatibility; add regression coverage.

## Existing functionality (baseline, no new release)

- Streamed text/JSONL analysis, severity filters and UTC hourly reports.

This records the current development baseline rather than inventing release dates or tags.
