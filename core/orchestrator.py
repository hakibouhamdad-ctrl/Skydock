"""Chef d'orchestre : relie réglages, modèles, agent, voix, historique et notifications."""
from __future__ import annotations

import logging
import shutil
from collections import OrderedDict
from typing import Callable

from PyQt6.QtCore import QObject, pyqtSignal

from .. import autostart, paths
from ..ai.model_manager import ModelManager
from ..ai.vision_capabilities import VisionState
from ..computer_use.action_executor import ActionExecutor
from ..computer_use.input_backend import InputBackend, WindowsInput
from ..config import Settings
from ..memory.conversation_manager import ConversationManager
from ..security.action_guard import ActionGuard
from ..vision.screen_analyzer import describe_screen
from ..vision.screen_capture import ScreenCapture
from ..vision.screen_monitor import ScreenMonitor
from ..voice.speech_output import SpeechOutput
from ..voice.voice_service import VoiceService
from .agent import Agent, AgentFailure
from .async_utils import run_async
from .background_service import BackgroundService
from .engine import Engine, RunContext
from .states import AgentState, TaskStatus

log = logging.getLogger(__name__)
MAX_TASKS_WITH_SCREENS = 6


class Orchestrator(QObject):
    notify = pyqtSignal(str, str, bool)            # titre, message, critique
    readiness_changed = pyqtSignal()
    screenshot_added = pyqtSignal(str, str)        # task_id, légende
    analysis_done = pyqtSignal(str, bool)          # texte, ok
    conversation_changed = pyqtSignal()
    transcript_ready = pyqtSignal(str)             # texte dicté à relire avant envoi
    observing_changed = pyqtSignal(bool)

    def __init__(self, settings: Settings, engine: Engine, models: ModelManager | None = None,
                 conversations: ConversationManager | None = None, voice: VoiceService | None = None,
                 backend_factory: Callable[[], InputBackend] = WindowsInput,
                 screen_capture: ScreenCapture | None = None, tts: SpeechOutput | None = None,
                 autostart_fn: Callable[[bool], bool] = autostart.set_enabled) -> None:
        super().__init__()
        self.settings, self.engine = settings, engine
        self.models = models or ModelManager(settings)
        self.conversations = conversations or ConversationManager(paths.data_dir() / "conversations.db")
        self.voice = voice or VoiceService(settings, engine)
        self.tts = tts or SpeechOutput()
        self._backend_factory, self._autostart = backend_factory, autostart_fn
        self._capture_override = screen_capture
        self.monitor = ScreenMonitor(self._new_capture(), settings.vision.continuous_interval_s)
        self.background = BackgroundService(engine, settings)
        self.screens: "OrderedDict[str, list[tuple[str, bytes]]]" = OrderedDict()
        self._started: set[str] = set()
        self._was_connected: bool | None = None
        self._analysis_busy = False

        engine.task_changed.connect(self._on_task)
        engine.message_added.connect(lambda tid, role, text: (self.conversations.add(role, text, tid), self.conversation_changed.emit()))
        engine.screenshot_taken.connect(self._on_screenshot)
        engine.confirmation_requested.connect(self._on_confirmation)
        engine.observing_changed.connect(lambda v: self.observing_changed.emit(v or self.monitor.active))
        self.monitor.observing_changed.connect(lambda v: self.observing_changed.emit(v or False))
        self.models.changed.connect(self._on_models_changed)
        self.voice.transcript.connect(self._on_transcript)
        self.voice.error.connect(lambda m: self.notify.emit("Voix", m, False))
        self.background.panic_triggered.connect(lambda: self.notify.emit("Skydock — arrêt d'urgence", "Tâche arrêtée (Ctrl+Alt+X).", True))

    # ------------------------------------------------------------------ démarrage
    def start(self) -> None:
        self._purge_retention()
        self.rebuild_runner()
        if self.settings.ai.mode == "ollama" or self.models.keys.has_key(self.settings.ai.api_provider):
            self.models.refresh()
        self.apply_settings()

    def _new_capture(self) -> ScreenCapture:
        return self._capture_override or ScreenCapture(self.settings.vision.max_dimension, self.settings.vision.monitor_index)

    def apply_settings(self) -> None:
        """À appeler après toute modification des paramètres : applique réellement chaque réglage."""
        self.monitor._cap = self._new_capture()
        self.monitor.interval_s = self.settings.vision.continuous_interval_s
        if self.settings.vision.observation_mode == "continuous":
            if self.monitor.active:
                self.monitor.stop()
            self.monitor.start()
        else:
            self.monitor.stop()
        self._autostart(self.settings.launch_on_startup)
        self.rebuild_runner()
        self.background._sync()
        try:
            self.settings.save()
        except OSError:
            log.exception("sauvegarde impossible")

    # ------------------------------------------------------------------ agent
    def readiness(self) -> tuple[bool, str]:
        return self.models.readiness()

    def rebuild_runner(self) -> None:
        ok, reason = self.models.readiness()
        label = self.models.display_label()
        self.engine.set_runner(self._run_agent if ok else None, label, reason)
        self.readiness_changed.emit()

    def _run_agent(self, ctx: RunContext) -> str:
        try:
            backend = self._backend_factory()
        except OSError as e:
            raise AgentFailure(str(e)) from e
        ex = ActionExecutor(backend)
        agent = Agent(self.models.provider(), self.models.model_name, self.settings, self._new_capture(), ex,
                      ActionGuard(self.settings.computer_use), cursor_fn=backend.cursor_pos)
        return agent.run(ctx)

    def submit(self, text: str, source: str = "texte"):
        text = text.strip()
        if not text:
            return None
        self.rebuild_runner() if not self.engine.has_runner else None
        self.conversations.add("user", text if source == "texte" else f"🎤 {text}")
        self.conversation_changed.emit()
        task = self.engine.submit(text)
        if task is not None and task.status is TaskStatus.FAILED:
            self.conversations.add("assistant", "⚠ " + (task.errors[-1] if task.errors else "Échec."), task.id)
            self.conversation_changed.emit()
        return task

    def _on_transcript(self, text: str) -> None:
        if self.settings.voice.confirm_transcript:
            self.transcript_ready.emit(text)
        else:
            self.submit(text, source="voix")

    # ------------------------------------------------------------------ analyse d'écran à la demande
    def analyze_screen(self, question: str = "") -> None:
        ok, why = self.models.readiness()
        if not ok:
            self.analysis_done.emit(why, False); return
        if self._analysis_busy or self.engine.busy:
            self.analysis_done.emit("Une analyse ou une tâche est déjà en cours.", False); return
        self._analysis_busy = True
        provider, model = self.models.provider(), self.models.model_name
        timeout = float(self.settings.ai.request_timeout_s)
        cap_obj = self._new_capture()
        self.engine.observing_changed.emit(True)

        def work():
            cap = cap_obj.capture()
            self.engine.observing_changed.emit(False)
            return describe_screen(provider, model, cap, question, timeout), cap

        def done(res, err):
            self._analysis_busy = False
            self.engine.observing_changed.emit(False)
            if err is not None:
                self.analysis_done.emit(f"Analyse impossible : {err}", False); return
            text, cap = res
            self._store_screen("analyse", "Analyse à la demande", cap.png)
            self.analysis_done.emit(text, True)

        run_async(work, done)

    # ------------------------------------------------------------------ captures
    def _on_screenshot(self, task_id: str, png: bytes, caption: str) -> None:
        self._store_screen(task_id, caption, png)

    def _store_screen(self, task_id: str, caption: str, png: bytes) -> None:
        lst = self.screens.setdefault(task_id, [])
        lst.append((caption, png))
        del lst[:-12]                                   # au plus 12 captures en mémoire par tâche
        while len(self.screens) > MAX_TASKS_WITH_SCREENS:
            self.screens.popitem(last=False)
        if self.settings.vision.keep_captures:
            d = paths.data_dir() / "captures" / task_id
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{len(list(d.iterdir())) + 1:03d}.png").write_bytes(png)
        self.screenshot_added.emit(task_id, caption)

    # ------------------------------------------------------------------ notifications
    def _on_task(self, d: dict) -> None:
        n, tid, st = self.settings.notifications, d["id"], d["status"]
        if st == TaskStatus.RUNNING.value and tid not in self._started:
            self._started.add(tid)
            if n.task_started:
                self.notify.emit("Skydock", f"Tâche commencée : {d['instruction'][:80]}", False)
        elif st == TaskStatus.PAUSED.value and n.task_paused:
            self.notify.emit("Skydock", "Tâche en pause", False)
        elif st == TaskStatus.DONE.value:
            if n.task_finished:
                self.notify.emit("Skydock", "Tâche terminée" + (" (vérifiée)" if d.get("verified") else " (non vérifiée)"), False)
            if self.settings.voice.tts_enabled:
                self.tts.speak(d.get("result") or "Tâche terminée")
            self.conversations.add("assistant", d.get("result") or "Tâche terminée.", tid); self.conversation_changed.emit()
        elif st == TaskStatus.FAILED.value:
            err = (d.get("errors") or ["Échec."])[-1]
            kind_model = err.startswith("Modèle indisponible")
            if (kind_model and n.model_unavailable) or (not kind_model and n.error):
                self.notify.emit("Skydock — modèle indisponible" if kind_model else "Skydock — erreur", err[:200], True)
            if tid in self._started:                     # les échecs immédiats sont déjà ajoutés par submit()
                self.conversations.add("assistant", "⚠ " + err, tid); self.conversation_changed.emit()
        elif st == TaskStatus.CANCELLED.value:
            self.conversations.add("assistant", "Tâche arrêtée.", tid); self.conversation_changed.emit()

    def _on_confirmation(self, cid: str, text: str) -> None:
        if self.settings.notifications.confirmation:
            self.notify.emit("Skydock — confirmation requise", text[:200], False)

    def _on_models_changed(self) -> None:
        c = self.models.status.connected
        if self._was_connected is True and c is False and self.settings.notifications.model_unavailable:
            self.notify.emit("Skydock", "Le fournisseur d'IA est déconnecté.", True)
        if c is not None:
            self._was_connected = c
        self.rebuild_runner()

    # ------------------------------------------------------------------ données
    def _purge_retention(self) -> None:
        days = self.settings.privacy.history_retention_days
        if days > 0:
            self.engine.tasks.purge_older_than(days)
            self.conversations.purge_older_than(days)

    def clear_history(self) -> None:
        self.engine.tasks.clear_history()
        self.conversations.clear_all()
        self.screens.clear()
        shutil.rmtree(paths.data_dir() / "captures", ignore_errors=True)
        self.conversation_changed.emit()

    def shutdown(self) -> None:
        self.monitor.stop()
        self.voice.release()
        self.tts.stop()
        self.engine.shutdown()
        self.conversations.close()
