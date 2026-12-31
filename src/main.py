import argparse
import json
import io
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

LEVEL = re.compile(r'\b((?ai:CRITICAL|ERROR|WARN(?:ING)?|INFO|DEBUG))\b')
TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:[0-5]\d)", re.ASCII)

def analyze(text):
    return dict(Counter(m.group(1).upper().replace('WARNING','WARN') for m in LEVEL.finditer(text)))


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("duplicate JSON field name")
        fields[key] = value
    return fields


def reject_json_constant(_: str) -> None:
    raise ValueError("nonstandard JSON constant")


@contextmanager
def open_input(path: Path | None, *, encoding: str, errors: str) -> Iterator[TextIO]:
    if path is not None:
        with Path(path).open(encoding=encoding, errors=errors) as stream:
            yield stream
    else:
        # Apply the same decoding policy to redirected bytes and local files.
        stream = io.TextIOWrapper(sys.stdin.buffer, encoding=encoding, errors=errors)
        try:
            yield stream
        finally:
            # stdin belongs to the caller, not this analysis.
            stream.detach()


def json_events(path: Path | None) -> Iterator[tuple[int, str, dict]]:
    # Keep undecodable bytes on their original line even if the stream reads ahead.
    with open_input(path, encoding="utf-8-sig", errors="surrogateescape") as stream:
        for line_number, line in enumerate(stream, start=1):
            if re.search(r"[\udc80-\udcff]", line):
                raise ValueError(f"line {line_number}: invalid UTF-8")
            if not line.strip():
                continue
            try:
                event = json.loads(line, object_pairs_hook=unique_fields, parse_constant=reject_json_constant)
            except RecursionError as exc:
                raise ValueError(f"line {line_number}: JSON is nested too deeply") from exc
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {line_number}: invalid JSON") from exc
            except ValueError as exc:
                # Avoid printing arbitrary content from the log.
                raise ValueError(f"line {line_number}: invalid or ambiguous JSON object") from exc
            level = event.get("level") if isinstance(event, dict) else None
            if not isinstance(level, str) or not level.isascii() or LEVEL.fullmatch(level) is None:
                raise ValueError(f"line {line_number}: missing or unsupported level")
            yield line_number, level.upper().replace("WARNING", "WARN"), event


def analyze_file(path: Path | None, input_format: str = "text") -> dict[str, int]:
    if input_format == "jsonl":
        return dict(Counter(level for _, level, _ in json_events(path)))
    counts = Counter()
    with open_input(path, encoding="utf-8", errors="replace") as stream:
        for line in stream:
            counts.update(analyze(line))
    return dict(counts)


def _period_counts(path: Path | None, minimum: int, levels: set[str] | None, period: str) -> list[dict]:
    buckets: dict[str, Counter[str]] = defaultdict(Counter)
    for line_number, level, event in json_events(path):
        timestamp = event.get("timestamp")
        if not isinstance(timestamp, str) or TIMESTAMP.fullmatch(timestamp) is None:
            raise ValueError(f"line {line_number}: expected an ISO 8601 timestamp with timezone")
        try:
            normalized = timestamp.replace("Z", "+00:00")
            # Python 3.10 accepts exactly three or six fractional digits.
            # Normalize to microseconds; truncation cannot change the hour.
            normalized = re.sub(
                r"\.([0-9]+)(?=[+-])",
                lambda match: "." + match.group(1)[:6].ljust(6, "0"),
                normalized,
            )
            utc = datetime.fromisoformat(normalized).astimezone(timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"line {line_number}: invalid timestamp") from exc
        if levels and level not in levels:
            continue
        key = (utc.date().isoformat() if period == "day" else
               utc.replace(minute=0, second=0, microsecond=0).isoformat().replace("+00:00", "Z"))
        buckets[key][level] += 1
    result = []
    for key, counts in sorted(buckets.items()):
        filtered = {level: count for level, count in sorted(counts.items()) if count >= minimum}
        if filtered:
            result.append({period: key, "counts": filtered})
    return result


def hour_counts(path: Path | None, minimum: int, levels: set[str] | None = None) -> list[dict]:
    return _period_counts(path, minimum, levels, "hour")


def day_counts(path: Path | None, minimum: int, levels: set[str] | None = None) -> list[dict]:
    return _period_counts(path, minimum, levels, "day")


def main():
    parser = argparse.ArgumentParser(description='Summarize local log severity markers.')
    parser.add_argument('file', type=Path, nargs="?", help="Local log file")
    parser.add_argument("--stdin", action="store_true", help="Read logs from standard input instead of a file")
    parser.add_argument('--min-count', type=int, default=1)
    parser.add_argument('--format', choices=('text', 'jsonl'), default='text',
                        help='Input format (default: text)')
    grouping = parser.add_mutually_exclusive_group()
    grouping.add_argument("--by-hour", action="store_true", help="Group JSON Lines severity counts into UTC hours")
    grouping.add_argument("--by-day", action="store_true", help="Group JSON Lines severity counts into UTC days")
    parser.add_argument("--level", action="append", type=str.upper,
                        choices=("DEBUG", "INFO", "WARN", "WARNING", "ERROR", "CRITICAL"),
                        help="Include this severity. Repeat to include multiple severities.")
    args = parser.parse_args()
    if args.stdin == (args.file is not None):
        parser.error("provide one file or --stdin, not both")
    if args.min_count < 1:
        parser.error('minimum count must be positive')
    if args.by_hour and args.format != "jsonl":
        parser.error("--by-hour requires --format jsonl")
    if args.by_day and args.format != "jsonl":
        parser.error("--by-day requires --format jsonl")
    levels = {"WARN" if level == "WARNING" else level for level in args.level or []}
    try:
        if args.by_hour:
            report = {"hours": hour_counts(args.file, args.min_count, levels)}
        elif args.by_day:
            report = {"days": day_counts(args.file, args.min_count, levels)}
        else:
            counts = analyze_file(args.file, args.format)
            report = {key: value for key, value in counts.items()
                      if value >= args.min_count and (not levels or key in levels)}
    except ValueError as exc:
        parser.exit(2, f'{exc}\n')
    except OSError as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps(report, indent=2))

if __name__ == '__main__':
    main()
