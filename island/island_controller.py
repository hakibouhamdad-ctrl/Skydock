"""Relie le moteur, la configuration et l'Island. Seul point de contact entre eux."""
from __future__ import annotations

import logging

from typing import Callable

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from ..config import IslandConfig, Settings
from ..core.engine import Engine
from ..core.states import AgentState
from .dynamic_island import DynamicIsland

log = logging.getLogger(__name__)


class IslandController(QObject):
    settings_requested = pyqtSignal()
    config_changed = pyqtSignal(object)      # IslandConfig

    def __init__(self, engine: Engine, settings: Settings, island: DynamicIsland | None = None,
                 submit_fn: Callable[[str], object] | None = None, mic_toggle: Callable[[], None] | None = None,
                 mic_available: Callable[[], bool] | None = None) -> None:
        super().__init__()
        self._engine, self._settings = engine, settings
        self._submit = submit_fn or engine.submit
        self._mic_toggle = mic_toggle
        self._mic_available = mic_available or (lambda: False)
        self.island = island or DynamicIsland(settings.island)
        self._revert_timer = QTimer(self); self._revert_timer.setSingleShot(True)
        self._revert_timer.timeout.connect(self._back_to_idle)
        self._previewing = False

        isl = self.island
        isl.submitted.connect(self._on_submitted)
        isl.pause_clicked.connect(engine.toggle_pause)
        isl.stop_clicked.connect(engine.stop)
        isl.settings_clicked.connect(self.settings_requested)
        isl.moved.connect(self._on_moved)
        isl.mic_clicked.connect(lambda: self._mic_toggle() if self._mic_toggle else None)
        isl.confirmation_answered.connect(engine.answer_confirmation)
        engine.confirmation_requested.connect(isl.show_confirmation)
        engine.confirmation_resolved.connect(lambda _cid: isl.hide_confirmation())
        engine.observing_changed.connect(isl.set_observing)

        engine.state_changed.connect(self._on_state)
        engine.progress_changed.connect(self._on_progress)
        engine.action_logged.connect(lambda _id, text: isl.set_preview(f"Dernière action : {text}"))
        engine.model_changed.connect(isl.set_model)
        isl.set_model(engine.model)
        self._sync_controls()
        isl.set_display_state(engine.state, engine.detail)
        isl._update_visibility()

    # ------------------------------------------------------------------ moteur → Island
    def _on_state(self, state_value: str, detail: str) -> None:
        state = AgentState(state_value)
        if self._previewing:
            return
        cfg = self.island.config
        self.island.set_display_state(state, detail)
        self._sync_controls()
        self.island.set_progress(None, visible=state in (AgentState.THINKING, AgentState.WORKING))
        self._revert_timer.stop()
        if state in (AgentState.SUCCESS, AgentState.ERROR):
            self._revert_timer.start(cfg.notification_duration_ms)
        if cfg.auto_expand_on_task and state in (AgentState.THINKING, AgentState.WORKING):
            self.island.expand(focus=False)

    def _on_progress(self, fraction: float, text: str) -> None:
        self.island.set_progress(None if fraction < 0 else fraction, visible=True)
        if text:
            self.island.set_preview(text)

    def _back_to_idle(self) -> None:
        if not self._engine.busy and not self._previewing:
            self.island.set_display_state(AgentState.IDLE, "")
            self.island.set_progress(None, visible=False)

    def refresh_controls(self) -> None:
        self._sync_controls()

    def _sync_controls(self) -> None:
        busy = self._engine.busy
        paused = self._engine.state is AgentState.PAUSED
        self.island.set_controls(can_pause=busy, paused=paused, can_stop=busy or self._engine.state is AgentState.LISTENING,
                                 mic_available=self._mic_available() and not busy)

    # ------------------------------------------------------------------ Island → moteur
    def _on_submitted(self, text: str) -> None:
        self._submit(text)
        self._sync_controls()

    def _on_moved(self, x: int, y: int) -> None:
        self._settings.island.offset_x, self._settings.island.offset_y = x, y
        self._settings.island.anchor = "custom"
        self.save()
        self.config_changed.emit(self._settings.island)

    # ------------------------------------------------------------------ configuration
    def apply_island_config(self, cfg: IslandConfig, persist: bool = True) -> None:
        self._settings.island = cfg.copy().validate()
        self.island.apply_config(self._settings.island)
        if persist:
            self.save()
        self.config_changed.emit(self._settings.island)

    def save(self) -> None:
        try:
            self._settings.save()
        except OSError:
            log.exception("sauvegarde des paramètres impossible")

    def begin_preview(self, state: AgentState | None) -> None:
        """Prévisualisation en direct depuis la fenêtre de personnalisation (n'affecte pas le moteur)."""
        if state is None:
            self._previewing = False
            self.island.set_display_state(self._engine.state, self._engine.detail)
            return
        self._previewing = True
        self._revert_timer.stop()
        self.island.set_display_state(state, "Aperçu")
        self.island.set_progress(None, visible=state in (AgentState.THINKING, AgentState.WORKING))
