import logging
from pathlib import Path
import re
import tempfile
import unittest

from problem_logging import OptionalVoiceDependencies, ProblemFileHandler


class ProblemLoggingTest(unittest.TestCase):
    def test_optional_voice_warnings_become_info_only(self):
        filter_ = OptionalVoiceDependencies()
        for message in filter_.MESSAGES:
            record = logging.LogRecord("discord.client", logging.WARNING, "test", 1, message, (), None)
            self.assertTrue(filter_.filter(record))
            self.assertEqual(record.levelno, logging.INFO)
            self.assertEqual(record.levelname, "INFO")
        record = logging.LogRecord("discord.client", logging.WARNING, "test", 1, "Another warning", (), None)
        filter_.filter(record)
        self.assertEqual(record.levelno, logging.WARNING)

    def test_lazy_creation_and_warning_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "logs"
            handler = ProblemFileHandler(path)
            logger = logging.getLogger("test.problem_logging")
            logger.setLevel(logging.DEBUG)
            logger.addHandler(handler)
            self.addCleanup(logger.removeHandler, handler)
            self.addCleanup(handler.close)
            logger.info("Подключено")
            self.assertFalse(path.exists())
            logger.warning("Первое предупреждение")
            logger.error("Вторая проблема")
            files = list(path.glob("*.log"))
            self.assertEqual(len(files), 1)
            self.assertRegex(files[0].name, r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\.log$")
            content = files[0].read_text(encoding="utf-8")
            self.assertIn("Первое предупреждение", content)
            self.assertIn("Вторая проблема", content)
            self.assertNotIn("Подключено", content)
            handler.close()


if __name__ == "__main__":
    unittest.main()
