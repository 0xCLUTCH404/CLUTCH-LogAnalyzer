import argparse
import json
import re
from collections import Counter
from pathlib import Path

LEVEL = re.compile(r'\b(CRITICAL|ERROR|WARN(?:ING)?|INFO|DEBUG)\b', re.I)

def analyze(text):
    return dict(Counter(m.group(1).upper().replace('WARNING','WARN') for m in LEVEL.finditer(text)))

def analyze_file(path: Path, input_format: str = "text") -> dict[str, int]:
    counts = Counter()
    errors = "strict" if input_format == "jsonl" else "replace"
    with Path(path).open(encoding="utf-8", errors=errors) as stream:
        for line_number, line in enumerate(stream, start=1):
            if input_format == "text":
                counts.update(analyze(line))
                continue
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {line_number}: invalid JSON") from exc
            level = event.get("level") if isinstance(event, dict) else None
            if not isinstance(level, str) or LEVEL.fullmatch(level) is None:
                raise ValueError(f"line {line_number}: missing or unsupported level")
            counts[level.upper().replace("WARNING", "WARN")] += 1
    return dict(counts)

def main():
    parser = argparse.ArgumentParser(description='Summarize local log severity markers.')
    parser.add_argument('file', type=Path)
    parser.add_argument('--min-count', type=int, default=1)
    parser.add_argument('--format', choices=('text', 'jsonl'), default='text',
                        help='Input format (default: text)')
    args = parser.parse_args()
    if args.min_count < 1:
        parser.error('minimum count must be positive')
    try:
        counts = analyze_file(args.file, args.format)
    except ValueError as exc:
        parser.exit(2, f'{exc}\n')
    except OSError as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps({k:v for k,v in counts.items() if v >= args.min_count}, indent=2))

if __name__ == '__main__':
    main()
