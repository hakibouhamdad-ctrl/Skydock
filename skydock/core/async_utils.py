"""Exécution hors du thread d'interface, avec retour sur le thread Qt."""
from __future__ import annotations

import logging
from typing import Any, Callable

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

log = logging.getLogger(__name__)


class _Signals(QObject):
    done = pyqtSignal(object, object)       # résultat, exception


class _Job(QRunnable):
    def __init__(self, fn: Callable[[], Any], signals: _Signals) -> None:
        super().__init__()
        self._fn, self.signals = fn, signals

    def run(self) -> None:
        try:
            self.signals.done.emit(self._fn(), None)
        except Exception as exc:  # noqa: BLE001
            self.signals.done.emit(None, exc)


_keep: set = set()


def run_async(fn: Callable[[], Any], on_done: Callable[[Any, Exception | None], None]) -> None:
    """Lance `fn` dans le pool de threads ; `on_done(résultat, erreur)` est appelé dans le thread Qt."""
    sig = _Signals()
    _keep.add(sig)

    def finish(result, err):
        _keep.discard(sig)
        on_done(result, err)

    sig.done.connect(finish)
    QThreadPool.globalInstance().start(_Job(fn, sig))
