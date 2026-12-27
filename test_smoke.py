import unittest
import main
class Smoke(unittest.TestCase):
 def test_import(self): self.assertIsNotNone(main)

class TextSeverityTests(unittest.TestCase):
    def test_only_ascii_severity_tokens_are_counted(self) -> None:
        text = "info Warning \u0130NFO \u0131nfo caf\u00e9INFO INFO\u00e9"
        self.assertEqual(main.analyze(text), {"INFO": 1, "WARN": 1})
