"""Ленивое создание журнала предупреждений и ошибок."""

from datetime import datetime
import logging
from pathlib import Path


class OptionalVoiceDependencies(logging.Filter):
    """Информация о необязательных голосовых библиотеках не является проблемой бота."""

    MESSAGES = frozenset({
        "PyNaCl is not installed, voice will NOT be supported",
        "davey is not installed, voice will NOT be supported",
    })

    def filter(self, record):
        if record.name == "discord.client" and record.levelno == logging.WARNING and record.getMessage() in self.MESSAGES:
            record.levelno = logging.INFO
            record.levelname = logging.getLevelName(logging.INFO)
        return True


class ProblemFileHandler(logging.Handler):
    def __init__(self, directory):
        super().__init__(level=logging.WARNING)
        self.directory = Path(directory)
        self.file_handler = None

    def emit(self, record):
        try:
            if self.file_handler is None:
                self.directory.mkdir(parents=True, exist_ok=True)
                filename = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d_%H-%M-%S.log")
                self.file_handler = logging.FileHandler(self.directory / filename, mode="a", encoding="utf-8")
                self.file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
            self.file_handler.emit(record)
        except Exception:
            self.handleError(record)

    def close(self):
        if self.file_handler is not None:
            self.file_handler.close()
        super().close()


def configure(directory):
    logging.basicConfig(level=logging.INFO)
    voice_logger = logging.getLogger("discord.client")
    if not any(isinstance(item, OptionalVoiceDependencies) for item in voice_logger.filters):
        voice_logger.addFilter(OptionalVoiceDependencies())
    handler = ProblemFileHandler(directory)
    logging.getLogger().addHandler(handler)
    return handler
