import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from main import hour_counts


class HourlyTests(unittest.TestCase):
    def test_timezone_normalization_and_sorted_filtered_buckets(self) -> None:
        events = [
            {"timestamp": "2026-01-02T03:01:00Z", "level": "ERROR"},
            {"timestamp": "2026-01-01T22:17:00-05:00", "level": "error"},
            {"timestamp": "2026-01-02T04:20:00+02:00", "level": "warning"},
            {"timestamp": "2026-01-02T02:25:00.32Z", "level": "WARN"},
            {"timestamp": "2026-01-02T03:35:00Z", "level": "INFO"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            self.assertEqual(hour_counts(path, 2), [
                {"hour": "2026-01-02T02:00:00Z", "counts": {"WARN": 2}},
                {"hour": "2026-01-02T03:00:00Z", "counts": {"ERROR": 2}},
            ])
            result = subprocess.run(
                [sys.executable, str((Path(__file__).resolve().parents[1] / "src" / "main.py")), str(path),
                 "--format", "jsonl", "--by-hour", "--level", "warning", "--level", "critical"],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(result.stdout), {"hours": [
                {"hour": "2026-01-02T02:00:00Z", "counts": {"WARN": 2}},
            ]})

    def test_invalid_timestamps_report_line_number_without_partial_output(self) -> None:
        script = (Path(__file__).resolve().parents[1] / "src" / "main.py")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            for timestamp in (None, "2026-01-02T03:00:00", "2026-01-02T03:00:00+04:99", "2026-02-31T03:00:00Z"):
                with self.subTest(timestamp=timestamp):
                    events = [{"timestamp": "2026-01-02T03:01:00Z", "level": "INFO"},
                              {"timestamp": timestamp, "level": "ERROR"}]
                    path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(script), str(path), "--format", "jsonl", "--by-hour"],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("line 2", result.stderr)
                    self.assertEqual(result.stdout, "")

    def test_fractional_seconds_with_different_precisions(self) -> None:
        fractions = ("1", "32", "123", "1234", "12345", "123456", "1234567")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            events = [{"timestamp": f"2026-01-02T03:59:59.{value}Z", "level": "INFO"}
                      for value in fractions]
            path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            self.assertEqual(hour_counts(path, 1), [
                {"hour": "2026-01-02T03:00:00Z", "counts": {"INFO": len(fractions)}},
            ])
