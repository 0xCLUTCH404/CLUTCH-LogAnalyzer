import json
import subprocess
import sys
import unittest
from pathlib import Path


SCRIPT = (Path(__file__).resolve().parents[1] / "src" / "main.py")


class StdinTests(unittest.TestCase):
    def run_cli(self, payload, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=payload, capture_output=True, timeout=10,
        )

    def test_text_pipeline_with_invalid_utf8_and_crlf(self):
        result = self.run_cli(b"INFO\r\n\xff WARN\r\nERROR\r\n", "--stdin", "--level", "warn")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"WARN": 1})

    def test_jsonl_pipeline_with_bom_and_hourly_buckets(self):
        payload = (b'\xef\xbb\xbf{"level":"ERROR","timestamp":"2026-01-02T03:01:00Z"}\r\n'
                   b'{"level":"error","timestamp":"2026-01-01T22:17:00-05:00"}\r\n')
        for args, expected in (
            ((), {"ERROR": 2}),
            (("--by-hour",), {"hours": [{"hour": "2026-01-02T03:00:00Z", "counts": {"ERROR": 2}}]}),
        ):
            with self.subTest(args=args):
                result = self.run_cli(payload, "--stdin", "--format", "jsonl", *args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), expected)

    def test_invalid_jsonl_emits_no_partial_report(self):
        for payload in (b'{"level":"INFO"}\n{"level":"ERROR","message":"\xff"}\n',
                        b'{"level":"INFO"}\n{"level":\n'):
            with self.subTest(payload=payload):
                result = self.run_cli(payload, "--stdin", "--format", "jsonl")
                self.assertEqual(result.returncode, 2)
                self.assertIn(b"line 2:", result.stderr)
                self.assertEqual(result.stdout, b"")

    def test_requires_exactly_one_input(self):
        for args in ((), ("examples/sample.log", "--stdin")):
            result = self.run_cli(b"INFO\n", *args)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"one file or --stdin", result.stderr)
