import json
import sys
import tempfile
import unittest
from pathlib import Path

import desktop


class DesktopTests(unittest.TestCase):
    def test_engine_roundtrip(self):
        values = {field[0]: field[3] for field in desktop.FIELDS}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            p = root / "test log.txt"
            p.write_text("ERROR hello\nINFO hi\n", encoding="utf-8")
            values["file"] = str(p)
            code, out, err = desktop.execute(desktop.arguments(values))
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out), {"ERROR": 1, "INFO": 1})

    def test_restores_argv_on_invalid_input(self):
        before = sys.argv
        code, _, diagnostic = desktop.execute(["--definitely-invalid-flag"])
        self.assertNotEqual(code, 0)
        self.assertTrue(diagnostic)
        self.assertIs(sys.argv, before)


if __name__ == "__main__":
    unittest.main()
