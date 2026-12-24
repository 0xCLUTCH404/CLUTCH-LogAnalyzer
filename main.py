import argparse
import json
import re
from collections import Counter
from pathlib import Path

LEVEL = re.compile(r'\b(CRITICAL|ERROR|WARN(?:ING)?|INFO|DEBUG)\b', re.I)

def analyze(text):
    return dict(Counter(m.group(1).upper().replace('WARNING','WARN') for m in LEVEL.finditer(text)))

def analyze_file(path):
    counts = Counter()
    with Path(path).open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            counts.update(analyze(line))
    return dict(counts)

def main():
    parser = argparse.ArgumentParser(description='Summarize local log severity markers.')
    parser.add_argument('file', type=Path)
    parser.add_argument('--min-count', type=int, default=1)
    args = parser.parse_args()
    if args.min_count < 1:
        parser.error('minimum count must be positive')
    try:
        counts = analyze_file(args.file)
    except OSError as exc:
        parser.exit(1, f'{exc}\n')
    print(json.dumps({k:v for k,v in counts.items() if v >= args.min_count}, indent=2))

if __name__ == '__main__':
    main()
