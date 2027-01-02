# CLUTCH Studio — Indexed event analysis

## Workflow

Import multiple JSONL, CSV, Windows-event JSON or text/syslog files; inspect severity, source and UTC timelines; search phrases and apply filters; correlate repeated authentication failures and error bursts in fixed UTC windows.

Import the two files in examples/ using JSONL, then search for authentication failed; run correlation with threshold 3 and window 5 minutes.

### Import provenance and evidence references

After a successful import, open **Import provenance** and export its manifest separately from analysis results. Each input receives an ordinal and basename (for example `[01] events.jsonl` and `[02] events.jsonl`), so different files with identical names remain distinguishable. SHA-256 covers the exact bytes that were read, including any BOM and original line endings. The manifest includes byte and event counts and flags inputs with identical content; it neither deduplicates events nor proves that the logs are authentic. The ordinary event count includes repeated inputs. No absolute input path or raw message is exported in this manifest.

When a source is absent, its file label is used instead of guessing an asset identity. File references are local to the current successful import. JSONL and text use one-based line numbers, CSV uses the physical starting line of each record (including quoted multiline fields), and Windows JSON uses one-based array positions. A failed import retains both the previous event index and its provenance manifest. Preserve the original files independently for evidence handling.

The analysis workspace runs in a worker thread. Search or sort the result table, navigate its pages, select an evidence row and review the chart/graph and explanatory notes. JSON exports use the versioned clutch-report/v1 schema; CSV exports contain result rows. The printable HTML report includes metrics, explanatory notes, metadata and up to 2,000 available evidence rows and relationships; the limits are shown explicitly. Open the HTML locally in a browser and use Print to save PDF. The presentation contains no scripts or external resources; sensitive text remains sensitive. Export destinations must not exist. Review outputs before sharing.

## Boundaries

Session-local SQLite index, up to 64 MiB/200,000 events, result cap 20,000; no live collection or distributed indexing. Correlation is a signal, not a confirmed incident.

Use only permitted data and trusted local directories. The desktop preview requires a successful platform build and further user acceptance testing.

## Verification

Run `python -m unittest discover -v` after installing the supported Python/Tk runtime.

## Timeline, source pivots and rolling detections

After importing events, use Timeline & trends to group all matching dated events into 1, 5, 15 or 60-minute UTC buckets. Filter by exact source, severity and UTC range. The Source pivots view lists event and error counts, error percentages and observed time bounds; use the exact source in Search & explore to inspect individual evidence.

Use Rolling correlation to find a threshold crossing even if events straddle a fixed bucket boundary. Select authentication-failure phrases or error severity; select per-source grouping or cross-source temporal clustering. The distinct-source threshold must be one for per-source grouping. An active signal is suppressed until counts fall below the configured threshold; these are triage signals, **not attribution or proof of compromise**. The first fixed-window correlation remains available.

### Reproduce the scale check

`python scripts/benchmark_studio.py --events 200000` generates synthetic JSONL in a temporary directory, indexes it locally, measures phrase search, timeline and rolling correlation, prints JSON and removes the temporary input. It never uses network or production data.

One local Linux execution (Python 3.12.16, SQLite 3.55.0, FTS5 enabled) used 200,000 synthetic events / 22,140,000 bytes: index + initial result 2.201 s; search 0.028 s (10,000 matches); timeline 0.375 s (56 buckets); rolling detection 0.325 s. These are one-run development measurements, not guaranteed performance, capacity beyond 200,000 events, or a production benchmark. The result view caps at 20,000 matching rows; counts and correlation use the entire current index.
