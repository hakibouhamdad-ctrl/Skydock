"""Observation continue facultative. Désactivée tant que l'utilisateur n'a pas choisi le mode « continu »."""
from __future__ import annotations

import logging

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..core.async_utils import run_async
from .screen_analyzer import changed_fraction
from .screen_capture import Capture, ScreenCapture

log = logging.getLogger(__name__)


class ScreenMonitor(QObject):
    observing_changed = pyqtSignal(bool)
    screen_changed = pyqtSignal(float)        # fraction modifiée depuis la capture précédente
    captured = pyqtSignal(object)             # Capture

    def __init__(self, capture: ScreenCapture, interval_s: int = 5) -> None:
        super().__init__()
        self._cap, self._last = capture, None
        self._busy = False
        self._timer = QTimer(self); self._timer.timeout.connect(self._tick)
        self.interval_s = interval_s

    @property
    def active(self) -> bool:
        return self._timer.isActive()

    def start(self) -> None:
        if not self.active:
            self._timer.start(max(2, self.interval_s) * 1000)
            self.observing_changed.emit(True)

    def stop(self) -> None:
        if self.active:
            self._timer.stop(); self._last = None
            self.observing_changed.emit(False)

    def _tick(self) -> None:
        if self._busy:
            return
        self._busy = True

        def done(cap, err):
            self._busy = False
            if err is not None or not self.active:
                if err is not None:
                    log.warning("capture continue impossible : %s", err)
                return
            frac = 1.0 if self._last is None else changed_fraction(self._last, cap)
            self._last = cap
            self.captured.emit(cap)
            self.screen_changed.emit(frac)

        run_async(self._cap.capture, done)
