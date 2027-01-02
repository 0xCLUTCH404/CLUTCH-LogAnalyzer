# CLUTCH-LogAnalyzer

## Current release — 1 January 2027 · Studio preview

**Windows x64 (desktop and laptop):** [Download CLUTCH-LogAnalyzer.exe](https://github.com/0xCLUTCH404/CLUTCH-LogAnalyzer/releases/download/desktop-preview-2027-01-01/CLUTCH-LogAnalyzer.exe) · [SHA256SUMS.txt](https://github.com/0xCLUTCH404/CLUTCH-LogAnalyzer/releases/download/desktop-preview-2027-01-01/SHA256SUMS.txt) · [Release details](https://github.com/0xCLUTCH404/CLUTCH-LogAnalyzer/releases/tag/desktop-preview-2027-01-01). Verify the checksum before running. The portable executable is unsigned; source files are for developers.

## CLUTCH Studio — development preview

**Indexed event analysis.** Import multiple JSONL, CSV, Windows-event JSON or text/syslog files; inspect severity, source and UTC timelines; search phrases and apply filters; correlate repeated authentication failures and error bursts in fixed UTC windows.

Use **Import provenance** to inspect and export a session-local evidence manifest: unique input labels, SHA-256 of exact imported bytes, size, event count and identical-content indicators. File paths and raw messages are excluded from this manifest; repeated content is flagged rather than removed. CSV evidence references the physical starting line, even for quoted multiline records.

Import the two files in examples/ using JSONL, then search for authentication failed; run correlation with threshold 3 and window 5 minutes.

See [Studio operator guide](docs/STUDIO.md) for workflow, limitations and verification. This is an experimental local workspace, not a production security product.
For development, launch the current Studio workspace with `python src/desktop.py`. The command-line interface remains supported.

## Windows desktop

For development from source, download and extract the repository, then double-click `scripts/Launch-Windows.cmd` (Python 3.10+ with Tk and the Windows Python launcher required), or run `python src/desktop.py`. The red, white and black interface uses the same CLI engine, runs analysis in a worker thread and supports copying and exporting reports. The terminal commands below remain available.

To build locally, run `scripts/Build-Windows.cmd` (installs PyInstaller 6.14.2 and creates `dist/CLUTCH-LogAnalyzer.exe`). The Windows Actions workflow builds and validates developer artifacts. Use the published executable above for normal installation. Review reports before sharing.

### 🇬🇧 English · When did the errors appear?

For a quick overview, count entries by severity. If the file contains one JSON event per line and each event has a timestamp, group the counts by UTC hour to see when the errors clustered.

### 🇫🇷 French · Lire un journal de deux façons

- **Vue d’ensemble** — combien d’entrées INFO, WARN ou ERROR ?
- **Vue horaire** — à quelles heures UTC ces événements se concentrent-ils ? Cette vue utilise les dates des événements JSON Lines.

## Usage
```sh
python src/main.py examples/sample.log
python src/main.py events.jsonl --format jsonl --min-count 2
python src/main.py events.jsonl --format jsonl --by-hour
python src/main.py events.jsonl --format jsonl --by-day --level ERROR
python src/main.py --stdin --format jsonl --by-hour < events.jsonl
python src/main.py events.jsonl --format jsonl --by-hour --level ERROR --level CRITICAL
```

Python 3.10 or later. The default text mode counts severity markers anywhere
in the log. JSON Lines mode reads one object per nonblank UTF-8 line (with an optional
byte-order mark at the start of the file) and
counts only its top-level `level` field. Supported levels are `DEBUG`, `INFO`,
`WARN`, `WARNING`, `ERROR` and `CRITICAL`, with ASCII case-insensitive spelling. Objects with
duplicate field names are rejected so a later value cannot silently replace one.

Use `--stdin` instead of a file path to analyze a redirected stream or pipeline.
Both text and JSON Lines modes use the same decoding and validation as files.
The complete summary is emitted when the input ends.

Malformed input exits with status 2 and produces no partial report. I/O errors
exit with status 1. Run the tests with `python -m unittest -v`.

Hourly and daily reports require a timezone-aware timestamp field such as
2026-01-02T03:01:00Z or 2026-01-01T22:01:00-05:00. Hours are sorted in UTC.
The minimum count applies to each severity independently within each bucket.
Use `--by-day` for sorted UTC calendar dates, returning a `days` array with
`day` (YYYY-MM-DD) and `counts` fields. Hourly and daily grouping are mutually
exclusive and require JSON Lines input.

— **CLUTCH0x**

## Documentation and contributing

- [Architecture](docs/ARCHITECTURE.md) · [Technical guide](docs/technical-guide.md)
- [Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)
- [CI runs](https://github.com/0xCLUTCH404/CLUTCH-LogAnalyzer/actions)


### Advanced Studio workflow

Use **Ordered event sequences** after importing logs. Enter two distinct literal phrases, maximum interval and same/different source grouping. A result links the latest strictly earlier first event to each matching second event, including source, file, line and session ID. Equal timestamps and expired pairs are excluded; results cap at 20,000 with a full match count. No raw messages in this export.
