import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


class MaxLevelFilter(logging.Filter):
    """
    Filter that only allows log records up to a specified maximum level.
    """

    def __init__(self, max_level):
        super().__init__()
        self.max_level = max_level

    def filter(self, record):
        return record.levelno <= self.max_level


def _build_file_handler(log_path: Path) -> RotatingFileHandler:
    handler = RotatingFileHandler(
        log_path,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"
        )
    )
    return handler


class LoggerManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(LoggerManager, cls).__new__(cls)
            cls._instance.logger = None
            cls._instance._file_handler = None
            cls._instance.setup_logger()
        return cls._instance

    def setup_logger(self):
        if self.logger is None:
            self.logger = logging.getLogger("logger")
            self.logger.setLevel(logging.DEBUG)

            fmt_datefmt = "%Y-%m-%d %H:%M:%S"

            info_handler = logging.StreamHandler()
            info_handler.setLevel(logging.INFO)
            info_handler.setFormatter(
                logging.Formatter("[*] %(asctime)s - %(message)s", fmt_datefmt)
            )
            info_handler.addFilter(MaxLevelFilter(logging.WARNING))
            self.logger.addHandler(info_handler)

            error_handler = logging.StreamHandler()
            error_handler.setLevel(logging.ERROR)
            error_handler.setFormatter(
                logging.Formatter("[!] %(asctime)s - %(message)s", fmt_datefmt)
            )
            self.logger.addHandler(error_handler)

            self._file_handler = _build_file_handler(Path("tiktok-recorder.log"))
            self.logger.addHandler(self._file_handler)

    def set_log_directory(self, directory: str) -> None:
        """Write the rotating log under directory (typically -output)."""
        log_dir = Path(directory)
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / "tiktok-recorder.log"
        if self._file_handler is not None:
            self.logger.removeHandler(self._file_handler)
            self._file_handler.close()
        self._file_handler = _build_file_handler(log_path)
        self.logger.addHandler(self._file_handler)


_manager = LoggerManager()
logger = _manager.logger


def set_log_directory(directory: str) -> None:
    """Move the rotating file log into directory."""
    _manager.set_log_directory(directory)
