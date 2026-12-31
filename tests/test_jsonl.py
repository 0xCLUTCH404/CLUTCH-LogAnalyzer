import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import analyze_file, hour_counts


class JsonLinesTests(unittest.TestCase):
    def test_counts_only_the_top_level_severity(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            log.write_text(
                '{"level":"warning","message":"ERROR DEBUG"}\n'
                '\n'
                '{"level":"WARN","context":{"level":"CRITICAL"}}\n'
                '{"level":"Info","message":"INFO INFO"}\n',
                encoding="utf-8",
            )
            self.assertEqual(analyze_file(log, "jsonl"), {"WARN": 2, "INFO": 1})
            self.assertEqual(analyze_file(log)["CRITICAL"], 1)

    def test_utf8_bom_is_accepted_only_at_the_start_of_the_file(self) -> None:
        event = '{"level":"INFO","timestamp":"2026-12-25T01:02:03Z"}'
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            log.write_text(event + "\n", encoding="utf-8-sig")
            self.assertEqual(analyze_file(log, "jsonl"), {"INFO": 1})
            self.assertEqual(hour_counts(log, 1), [
                {"hour": "2026-12-25T01:00:00Z", "counts": {"INFO": 1}},
            ])
            log.write_text(event + "\n\ufeff" + event + "\n", encoding="utf-8-sig")
            with self.assertRaisesRegex(ValueError, "line 2"):
                analyze_file(log, "jsonl")

    def test_invalid_records_fail_without_partial_output(self) -> None:
        script = (Path(__file__).resolve().parents[1] / "src" / "main.py")
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            for record in ('{"level":', '[]', '{"message":"ERROR"}', '{"level":"trace"}',
                           '{"level":"ERROR","level":"INFO"}', '{"level":"\u0130NFO"}'):
                with self.subTest(record=record):
                    log.write_text(f'{{"level":"INFO"}}\n{record}\n', encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(script), str(log), "--format", "jsonl"],
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("line 2", result.stderr)

    def test_invalid_utf8_reports_the_record_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            log.write_bytes(b'{"level":"INFO"}\r\n{"level":"WARN","message":"\xff"}\r\n')
            with self.assertRaisesRegex(ValueError, "line 2: invalid UTF-8"):
                analyze_file(log, "jsonl")

    def test_json_recursion_error_includes_line_number(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            log.write_text('\n{"level":"INFO"}\n', encoding="utf-8")
            with patch("main.json.loads", side_effect=RecursionError):
                with self.assertRaisesRegex(ValueError, "line 2: JSON is nested too deeply"):
                    analyze_file(log, "jsonl")

    def test_nonstandard_json_constants_report_the_record_line(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            for constant in ("NaN", "Infinity", "-Infinity"):
                with self.subTest(constant=constant):
                    log.write_text('{"level":"INFO"}\n{"level":"WARN","value":' + constant + '}\n',
                                   encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "line 2: invalid"):
                        analyze_file(log, "jsonl")

    def test_cli_applies_minimum_to_json_lines(self) -> None:
        script = (Path(__file__).resolve().parents[1] / "src" / "main.py")
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "events.jsonl"
            log.write_text(
                '{"level":"INFO"}\n{"level":"ERROR"}\n{"level":"ERROR"}\n',
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, str(script), str(log), "--format", "jsonl", "--min-count", "2"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), '{\n  "ERROR": 2\n}')
