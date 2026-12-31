import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from main import day_counts

SCRIPT = (Path(__file__).resolve().parents[1] / "src" / "main.py")

class DailyTests(unittest.TestCase):
    def test_groups_by_utc_day_across_offsets_and_sorts(self) -> None:
        events = [
            {"timestamp": "2026-01-02T00:01:00Z", "level": "ERROR"},
            {"timestamp": "2026-01-01T22:17:00-05:00", "level": "ERROR"},
            {"timestamp": "2026-01-02T00:30:00+02:00", "level": "warning"},
            {"timestamp": "2026-01-01T22:25:00.32Z", "level": "WARN"},
            {"timestamp": "2026-01-02T03:35:00Z", "level": "INFO"},
        ]
        payload = "\n".join(map(json.dumps, events))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text(payload, encoding="utf-8")
            self.assertEqual(day_counts(path, 2), [
                {"day": "2026-01-01", "counts": {"WARN": 2}},
                {"day": "2026-01-02", "counts": {"ERROR": 2}},
            ])
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--stdin", "--format", "jsonl",
             "--by-day", "--level", "WARNING", "--min-count", "2"],
            input=payload, capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertEqual(json.loads(result.stdout), {"days": [
            {"day": "2026-01-01", "counts": {"WARN": 2}},
        ]})

    def test_invalid_date_and_conflicting_grouping_never_emit_partial_report(self) -> None:
        payload = ('{"timestamp":"2026-01-02T00:01:00Z","level":"INFO"}\n'
                   '{"timestamp":"2026-01-02T00:01:00","level":"ERROR"}\n')
        for flags, diagnostic in (
            (["--format", "jsonl", "--by-day"], "line 2"),
            (["--by-day"], "requires --format jsonl"),
            (["--format", "jsonl", "--by-hour", "--by-day"], "not allowed"),
        ):
            with self.subTest(flags=flags):
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), "--stdin", *flags],
                    input=payload, capture_output=True, text=True, check=False, timeout=10,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn(diagnostic, result.stderr)
                self.assertEqual(result.stdout, "")
