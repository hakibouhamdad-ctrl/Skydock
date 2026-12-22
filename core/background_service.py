"""Surveillance d'arrière-plan : arrêt d'urgence clavier pendant qu'une tâche tourne."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..computer_use.input_backend import panic_pressed
from ..config import Settings
from .engine import Engine


class BackgroundService(QObject):
    panic_triggered = pyqtSignal()

    def __init__(self, engine: Engine, settings: Settings, panic_fn: Callable[[], bool] = panic_pressed) -> None:
        super().__init__()
        self._engine, self._settings, self._panic = engine, settings, panic_fn
        self._timer = QTimer(self); self._timer.setInterval(120); self._timer.timeout.connect(self._poll)
        engine.state_changed.connect(lambda *_: self._sync())
        engine.task_changed.connect(lambda *_: self._sync())

    def _sync(self) -> None:
        want = self._engine.busy and self._settings.computer_use.panic_hotkey_enabled
        if want and not self._timer.isActive():
            self._timer.start()
        elif not want and self._timer.isActive():
            self._timer.stop()                      # aucun sondage quand rien ne tourne

    def _poll(self) -> None:
        if self._engine.busy and self._panic():
            self._engine.stop()
            self.panic_triggered.emit()
