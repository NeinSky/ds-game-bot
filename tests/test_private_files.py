import json
from pathlib import Path
import tempfile
import unittest

from scripts.check_private_files import check


class PrivateFilesTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.example = self.root / "example_config.json"
        self.example.write_text(json.dumps({"bot_token": ""}), encoding="utf-8")

    def test_safe_files(self):
        self.assertEqual(check(self.root, ["example_config.json", "profiles/.gitkeep"]), [])

    def test_private_files_are_rejected(self):
        errors = check(self.root, ["config.json", "profiles/1/2.json", "logs/problem.log"])
        self.assertEqual(len(errors), 3)

    def test_nonempty_token_is_rejected_without_printing_it(self):
        self.example.write_text(json.dumps({"bot_token": "example-value"}), encoding="utf-8")
        errors = check(self.root, [])
        self.assertEqual(len(errors), 1)
        self.assertNotIn("example-value", errors[0])

    def test_invalid_example_is_rejected(self):
        self.example.write_text("{", encoding="utf-8")
        self.assertTrue(check(self.root, []))


if __name__ == "__main__":
    unittest.main()
