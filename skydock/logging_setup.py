"""Journalisation avec masquage systématique des secrets."""
from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler

from . import paths

_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{8})[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|bearer|token|secret)(['\"]?\s*[:=]\s*['\"]?)([^\s'\",}]{6,})"),
    re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._\-]{10,})"),
]


def redact(text: str) -> str:
    text = _PATTERNS[0].sub(r"\1…[masqué]", text)
    text = _PATTERNS[2].sub(lambda m: f"{m.group(1)}[masqué]", text)      # Bearer d'abord
    text = _PATTERNS[1].sub(lambda m: f"{m.group(1)}{m.group(2)}[masqué]", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = redact(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


def setup_logging(verbose: bool = False) -> None:
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    redact_filter = RedactingFilter()
    handlers: list[logging.Handler] = []
    try:
        handlers.append(RotatingFileHandler(paths.log_file(), maxBytes=1_000_000,
                                            backupCount=3, encoding="utf-8"))
    except OSError:
        pass
    if sys.stderr is not None:                    # absent dans un exécutable « windowed »
        handlers.append(logging.StreamHandler())
    for h in handlers:
        h.setFormatter(fmt)
        h.addFilter(redact_filter)
        root.addHandler(h)
