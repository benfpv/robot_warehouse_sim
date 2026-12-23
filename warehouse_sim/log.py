"""The log file.  Only the dashboard keeps one: a run without a window prints its score."""

import logging
from logging.handlers import RotatingFileHandler

from warehouse_sim.settings import Settings

_LARGEST = 5_000_000  # bytes, after which a new file is begun
_OLD_FILES = 3  # kept beside it


class _File(RotatingFileHandler):
    def doRollover(self) -> None:
        try:
            super().doRollover()
        except OSError:  # Windows, when a second window has the file open
            self.maxBytes = 0  # so this run stays with it, and the next one begins a new file


def start(settings: Settings) -> None:
    """Write what the simulation logs to its file, and warnings to the console as well."""
    logger = logging.getLogger("warehouse_sim")
    logger.setLevel(settings.log.level)
    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
    logger.addHandler(console)
    try:
        file = _File(
            settings.log.file,
            maxBytes=_LARGEST,
            backupCount=_OLD_FILES,
            encoding="utf-8",
        )
    except OSError as error:
        logger.warning("no log is kept: %s", error)
        return
    file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger.addHandler(file)
