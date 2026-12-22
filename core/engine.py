"""Moteur Skydock — indépendant de toute fenêtre.

Le moteur possède l'état de l'agent, exécute les tâches dans un thread dédié et
expose des signaux Qt (QtCore uniquement, aucun widget). La fermeture de la fenêtre
principale n'a donc aucun effet sur lui.

Un « runner » (l'agent IA, branché en phase 5/6) reçoit un `RunContext` dont
`checkpoint()` applique réellement Pause (bloquante) et Stop (exception).
Tant qu'aucun runner n'est branché, une instruction échoue honnêtement — rien n'est simulé.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import Callable

from PyQt6.QtCore import QObject, pyqtSignal

from .states import AgentState, TaskStatus
from .task_manager import Task, TaskManager

log = logging.getLogger(__name__)


class TaskCancelled(Exception):
    pass


class UserFacingError(Exception):
    """Erreur dont le message est destiné tel quel à l'utilisateur (pas de nom de classe)."""


class RunContext:
    """Passé au runner : point de contrôle coopératif + journal des actions."""

    def __init__(self, engine: "Engine", task: Task) -> None:
        self._engine = engine
        self.task = task
        self._stop = threading.Event()
        self._resume = threading.Event()
        self._resume.set()

    # --- contrôle (appelé par le moteur)
    def request_stop(self) -> None:
        self._stop.set()
        self._resume.set()        # débloque une pause en cours

    def request_pause(self) -> None:
        self._resume.clear()

    def request_resume(self) -> None:
        self._resume.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    @property
    def paused(self) -> bool:
        return not self._resume.is_set()

    # --- utilisé par le runner
    def checkpoint(self) -> None:
        """À appeler entre deux actions : bloque si pause, lève TaskCancelled si stop."""
        while not self._resume.wait(0.1):
            if self._stop.is_set():
                break
        if self._stop.is_set():
            raise TaskCancelled()

    def set_state(self, state: AgentState, detail: str = "") -> None:
        if self._engine._ctx is self:
            self._engine._set_state(state, detail)

    def confirm(self, text: str, timeout: float = 90.0) -> bool:
        """Demande l'accord de l'utilisateur (bloquant). Refus automatique après `timeout` secondes."""
        return self._engine._await_confirmation(self, text, timeout)

    def message(self, role: str, text: str) -> None:
        self._engine.message_added.emit(self.task.id, role, text)

    def screenshot(self, png: bytes, caption: str) -> None:
        self._engine.screenshot_taken.emit(self.task.id, png, caption)

    def set_observing(self, value: bool) -> None:
        self._engine.observing_changed.emit(value)

    def pause_self(self, reason: str) -> None:
        """L'agent se met lui-même en pause (ex. reprise manuelle détectée)."""
        self._engine.pause(reason)

    def log_action(self, text: str) -> None:
        self.task.actions.append(text)
        self._engine._tasks.update(self.task)
        self._engine.action_logged.emit(self.task.id, text)

    def progress(self, fraction: float | None, text: str = "") -> None:
        self._engine.progress_changed.emit(-1.0 if fraction is None else max(0.0, min(1.0, fraction)), text)


Runner = Callable[[RunContext], str]


class Engine(QObject):
    state_changed = pyqtSignal(str, str)         # état, détail
    task_changed = pyqtSignal(dict)
    action_logged = pyqtSignal(str, str)         # task_id, texte
    progress_changed = pyqtSignal(float, str)    # fraction (-1 = indéterminé), texte
    model_changed = pyqtSignal(str)
    confirmation_requested = pyqtSignal(str, str)   # id, texte
    confirmation_resolved = pyqtSignal(str)
    screenshot_taken = pyqtSignal(str, bytes, str)  # task_id, PNG, légende
    message_added = pyqtSignal(str, str, str)       # task_id, rôle, texte
    observing_changed = pyqtSignal(bool)

    def __init__(self, tasks: TaskManager | None = None) -> None:
        super().__init__()
        self._tasks = tasks or TaskManager()
        self._runner: Runner | None = None
        self._ctx: RunContext | None = None
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._state = AgentState.IDLE
        self._detail = ""
        self._model = ""
        self._unavailable_reason = "Aucun modèle IA n'est configuré."
        self._pending: dict[str, tuple[threading.Event, list[bool], str]] = {}

    # ------------------------------------------------------------ propriétés
    @property
    def state(self) -> AgentState:
        return self._state

    @property
    def detail(self) -> str:
        return self._detail

    @property
    def tasks(self) -> TaskManager:
        return self._tasks

    @property
    def model(self) -> str:
        return self._model

    @property
    def has_runner(self) -> bool:
        return self._runner is not None

    @property
    def busy(self) -> bool:
        return self._ctx is not None

    def set_runner(self, runner: Runner | None, model_label: str = "", reason: str = "") -> None:
        """Branche l'agent. Sans runner, `reason` explique pourquoi (affiché à l'utilisateur)."""
        self._runner = runner
        self._model = model_label
        if runner is None and reason:
            self._unavailable_reason = reason
        self.model_changed.emit(model_label)

    @property
    def unavailable_reason(self) -> str:
        return self._unavailable_reason

    @property
    def pending_confirmation(self) -> tuple[str, str] | None:
        for cid, (_ev, _res, text) in self._pending.items():
            return cid, text
        return None

    def answer_confirmation(self, cid: str, allowed: bool) -> None:
        item = self._pending.get(cid)
        if item is not None:
            item[1].append(bool(allowed))
            item[0].set()

    def set_external_state(self, state: AgentState, detail: str = "") -> None:
        """État imposé par un service externe (voix) — sans effet pendant une tâche."""
        if not self.busy:
            self._set_state(state, detail)

    def set_listening(self, listening: bool) -> None:
        self.set_external_state(AgentState.LISTENING if listening else AgentState.IDLE, "Je vous écoute" if listening else "")

    # ------------------------------------------------------------ commandes
    def submit(self, instruction: str) -> Task | None:
        instruction = instruction.strip()
        if not instruction:
            return None
        with self._lock:
            if self.busy:
                self._set_state(self._state, "Une tâche est déjà en cours — arrêtez-la d'abord.")
                return None
            task = self._tasks.create(instruction)
            if self._runner is None:
                task.status = TaskStatus.FAILED
                task.finished_at = time.time()
                task.errors.append(self._unavailable_reason)
                self._tasks.update(task)
                self.task_changed.emit(task.to_dict())
                self._set_state(AgentState.ERROR, self._unavailable_reason)
                return task
            ctx = RunContext(self, task)
            self._ctx = ctx
            task.status = TaskStatus.RUNNING
            self._tasks.update(task)
            self.task_changed.emit(task.to_dict())
            self._set_state(AgentState.THINKING, instruction)
            self._thread = threading.Thread(target=self._run, args=(ctx,), name="skydock-agent", daemon=True)
            self._thread.start()
            return task

    def pause(self, reason: str = "") -> bool:
        with self._lock:
            if not self.busy or self._ctx is None or self._ctx.paused:
                return False
            self._ctx.request_pause()
            self._ctx.task.status = TaskStatus.PAUSED
            self._tasks.update(self._ctx.task)
            self.task_changed.emit(self._ctx.task.to_dict())
            self._set_state(AgentState.PAUSED, reason or "Tâche en pause")
            return True

    def resume(self) -> bool:
        with self._lock:
            if not self.busy or self._ctx is None or not self._ctx.paused:
                return False
            self._ctx.request_resume()
            self._ctx.task.status = TaskStatus.RUNNING
            self._tasks.update(self._ctx.task)
            self.task_changed.emit(self._ctx.task.to_dict())
            self._set_state(AgentState.WORKING, "Reprise")
            return True

    def toggle_pause(self) -> bool:
        return self.resume() if (self._ctx is not None and self._ctx.paused and self.busy) else self.pause()

    def stop(self) -> bool:
        with self._lock:
            if not self.busy or self._ctx is None:
                return False
            self._ctx.request_stop()
            return True

    def shutdown(self, timeout: float = 5.0) -> None:
        """Arrêt propre : demande l'arrêt de la tâche et attend le thread."""
        self.stop()
        t = self._thread
        if t is not None:
            t.join(timeout)
        self._tasks.close()

    # ------------------------------------------------------------ interne
    def _await_confirmation(self, ctx: RunContext, text: str, timeout: float) -> bool:
        cid = uuid.uuid4().hex[:8]
        ev, res = threading.Event(), []
        self._pending[cid] = (ev, res, text)
        self.confirmation_requested.emit(cid, text)
        self._set_state(AgentState.WORKING, "Confirmation requise : " + text)
        end = time.monotonic() + timeout
        try:
            while not ev.wait(0.1):
                if ctx.stopped:
                    raise TaskCancelled()
                if time.monotonic() > end:
                    return False                 # silence = refus
            return bool(res and res[0])
        finally:
            self._pending.pop(cid, None)
            self.confirmation_resolved.emit(cid)

    def _set_state(self, state: AgentState, detail: str = "") -> None:
        self._state, self._detail = state, detail
        self.state_changed.emit(state.value, detail)

    def _run(self, ctx: RunContext) -> None:
        task = ctx.task
        try:
            result = self._runner(ctx) if self._runner else ""
            ctx.checkpoint()
            self._finish(task, TaskStatus.DONE, AgentState.SUCCESS, "Tâche terminée", result=result or "")
        except TaskCancelled:
            self._finish(task, TaskStatus.CANCELLED, AgentState.IDLE, "Tâche arrêtée",
                         error="Arrêtée par l'utilisateur.")
        except Exception as exc:  # noqa: BLE001 — le moteur ne doit jamais mourir
            log.exception("échec de la tâche %s", task.id)
            self._finish(task, TaskStatus.FAILED, AgentState.ERROR, str(exc), error=str(exc) if isinstance(exc, UserFacingError) else f"{type(exc).__name__}: {exc}")

    def _finish(self, task: Task, status: TaskStatus, state: AgentState, detail: str,
                result: str = "", error: str = "") -> None:
        task.status, task.result, task.finished_at = status, result, time.time()
        if error:
            task.errors.append(error)
        self._tasks.update(task)
        with self._lock:
            self._ctx = None          # libéré AVANT l'état final : les boutons reflètent « plus de tâche »
        self.task_changed.emit(task.to_dict())
        self._set_state(state, detail)
