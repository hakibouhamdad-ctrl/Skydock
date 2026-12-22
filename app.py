"""Démarrage de Skydock : instance unique, moteur, Island, tray."""
from __future__ import annotations

import argparse
import logging
import signal
import sys

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication

from . import APP_NAME, __version__, paths
from .config import Settings
from .memory.conversation_manager import ConversationManager
from .core.engine import Engine
from .core.orchestrator import Orchestrator
from .core.states import AgentState
from .core.task_manager import TaskManager
from .island.island_controller import IslandController
from .interface.main_window import MainWindow
from .interface.onboarding import OnboardingWizard
from .island.island_customization import IslandCustomizationDialog
from .logging_setup import setup_logging
from .tray.tray_manager import TrayManager

log = logging.getLogger(__name__)
SERVER_NAME = "SkydockSingleInstance"


class SingleInstance(QObject):
    """Une seule instance : la seconde prévient la première puis se termine."""

    def __init__(self, name: str = SERVER_NAME) -> None:
        super().__init__()
        self._name = name
        self._server: QLocalServer | None = None
        self.on_activate = lambda: None

    def already_running(self) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self._name)
        if sock.waitForConnected(300):
            sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(300); sock.disconnectFromServer()
            return True
        return False

    def listen(self) -> bool:
        QLocalServer.removeServer(self._name)       # nettoie un socket orphelin après un crash
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_conn)
        return self._server.listen(self._name)

    def _on_conn(self) -> None:
        assert self._server is not None
        while (conn := self._server.nextPendingConnection()) is not None:
            conn.waitForReadyRead(200); conn.readAll(); conn.disconnectFromServer()
            self.on_activate()


class SkydockApp(QObject):
    def __init__(self, qt: QApplication, settings: Settings, engine: Engine | None = None,
                 orchestrator: Orchestrator | None = None) -> None:
        super().__init__()
        self.qt, self.settings = qt, settings
        self.engine = engine or Engine(TaskManager(paths.database_file()))
        self.orch = orchestrator or Orchestrator(settings, self.engine)
        self.island_ctl = IslandController(self.engine, settings, submit_fn=self.orch.submit,
                                           mic_toggle=self.orch.voice.toggle,
                                           mic_available=lambda: self.orch.voice.availability()[0])
        self.tray = TrayManager(self)
        self.main_window: MainWindow | None = None
        self._dialog: IslandCustomizationDialog | None = None
        self._wizard = None
        self._quitting = False

        t = self.tray
        t.open_main.connect(lambda: self.open_main())
        t.open_settings.connect(lambda: self.open_main("settings"))
        t.toggle_island.connect(self.toggle_island)
        t.toggle_pause.connect(self.engine.toggle_pause)
        t.open_island_settings.connect(self.open_island_settings)
        t.quit_requested.connect(self.quit_completely)
        self.island_ctl.settings_requested.connect(self.open_island_settings)
        self.engine.state_changed.connect(self._on_state)
        self.orch.notify.connect(self._notify)
        self.orch.transcript_ready.connect(self._review_transcript)
        self.orch.voice.listening_changed.connect(lambda _v: self.island_ctl.refresh_controls())
        self.orch.readiness_changed.connect(self.island_ctl.refresh_controls)
        qt.aboutToQuit.connect(self._cleanup)

    def start(self, show_window: bool = True) -> None:
        if self.tray.available():
            self.tray.show()
        else:
            log.warning("zone de notification indisponible")
        self.orch.start()
        self.island_ctl.island.set_user_visible(True)
        self.island_ctl.refresh_controls()
        if show_window or not self.settings.first_run_done:
            self.open_main()

    # ------------------------------------------------------------------ fenêtres
    def open_main(self, page: str = "home") -> None:
        if self.main_window is None:
            self.main_window = MainWindow(self.orch, self.island_ctl, self.open_island_settings, self.open_onboarding)
            self.main_window.destroyed.connect(lambda *_: setattr(self, "main_window", None))
            self.main_window.show()
            if not self.settings.first_run_done:
                QTimer.singleShot(0, self.open_onboarding)
        self.main_window.show_page(page)
        self.main_window.showNormal(); self.main_window.raise_(); self.main_window.activateWindow()

    def open_onboarding(self) -> None:
        if self._wizard is not None:
            return
        self._wizard = OnboardingWizard(self.orch, self.island_ctl, self.main_window)
        self._wizard.finished.connect(lambda _r: setattr(self, "_wizard", None))
        self._wizard.open()

    def toggle_island(self) -> None:
        isl = self.island_ctl.island
        isl.set_user_visible(not isl.user_visible)
        self.tray.set_island_visible(isl.user_visible)

    def show_island(self) -> None:
        """Seconde instance lancée : on affiche l'Island et la fenêtre principale de l'instance existante."""
        isl = self.island_ctl.island
        isl.set_user_visible(True); self.tray.set_island_visible(True)
        self.open_main()

    def open_island_settings(self) -> None:
        if self._dialog is not None:
            self._dialog.raise_(); self._dialog.activateWindow(); return
        self._dialog = IslandCustomizationDialog(self.island_ctl)
        self._dialog.finished.connect(lambda _r: setattr(self, "_dialog", None))
        self._dialog.show(); self._dialog.raise_(); self._dialog.activateWindow()

    # ------------------------------------------------------------------ événements
    def _on_state(self, state: str, detail: str) -> None:
        self.tray.set_pause_state(self.engine.busy, state == AgentState.PAUSED.value)
        self.tray.icon.setToolTip(f"Skydock — {state}")

    def _review_transcript(self, text: str) -> None:
        w = self.main_window
        if w is not None and w.isActiveWindow() and w.stack.currentWidget() is w.pages["assistant"]:
            w.pages["assistant"].input.setText(text); w.pages["assistant"].input.setFocus()
        elif self.island_ctl.island.user_visible:
            self.island_ctl.island.set_input_text(text)
        else:
            self.open_main("assistant"); self.main_window.pages["assistant"].input.setText(text)

    def _notify(self, title: str, message: str, critical: bool) -> None:
        self.tray.notify(title, message, critical)

    def quit_completely(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        log.info("arrêt complet demandé")
        self.qt.quit()

    def _cleanup(self) -> None:
        self.orch.shutdown()                 # arrête la tâche en cours, la voix, l'observation, ferme les bases
        self.island_ctl.save()
        if self.main_window is not None:
            self.main_window.hide()
        self.island_ctl.island.hide()
        self.tray.hide()


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="skydock")
    parser.add_argument("--background", action="store_true", help="démarrage discret (Windows)")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--self-test", metavar="FICHIER", help="vérifie le démarrage (CI/exécutable) et écrit le résultat")
    args = parser.parse_args(argv)
    if args.version:
        print(f"{APP_NAME} {__version__}")
        return 0
    if args.self_test:
        return self_test(args.self_test)
    setup_logging(args.verbose)
    qt = QApplication(sys.argv[:1])
    qt.setApplicationName(APP_NAME); qt.setApplicationVersion(__version__)
    qt.setQuitOnLastWindowClosed(False)       # fermer une fenêtre ne ferme jamais Skydock
    qt.setWindowIcon(QIcon(str(paths.asset("skydock.png"))))

    single = SingleInstance()
    if single.already_running():
        log.info("Skydock est déjà lancé — instance existante activée")
        return 0
    if not single.listen():
        log.warning("verrou d'instance unique indisponible")
    settings = Settings.load()
    app = SkydockApp(qt, settings)
    single.on_activate = app.show_island
    app.start(show_window=not args.background)
    signal.signal(signal.SIGINT, lambda *_: app.quit_completely())
    heartbeat = QTimer(); heartbeat.start(500); heartbeat.timeout.connect(lambda: None)   # laisse passer SIGINT
    code = qt.exec()
    return code


def self_test(out_path: str) -> int:
    """Démarre le moteur et l'Island sans interaction : prouve que l'exécutable contient tout le nécessaire."""
    import os
    import tempfile
    from pathlib import Path
    report: list[str] = []
    ok = True
    try:
        os.environ["SKYDOCK_DATA_DIR"] = tempfile.mkdtemp(prefix="skydock-selftest-")
        qt = QApplication(sys.argv[:1])
        for name in ("logo.png", "logo_white.png", "skydock.png", "skydock.ico"):
            present = paths.asset(name).exists()
            ok &= present
            report.append(f"asset {name}: {'OK' if present else 'MANQUANT'}")
        settings = Settings()
        settings.island.animations_enabled = False
        engine = Engine()
        ctl = IslandController(engine, settings)
        ctl.island._update_visibility()
        qt.processEvents()
        report.append(f"island visible: {ctl.island.isVisible()}")
        ok &= ctl.island.isVisible()
        task = engine.submit("auto-test")
        report.append(f"tâche sans modèle -> {task.status.value if task else None}")
        ok &= bool(task) and task.status.value == "failed"
        orch = Orchestrator(settings, engine, conversations=ConversationManager())
        win = MainWindow(orch, ctl, lambda: None, lambda: None)
        win.show(); qt.processEvents()
        report.append(f"fenêtre principale : {len(win.pages)} pages")
        ok &= len(win.pages) == 6
        win.close(); qt.processEvents()
        required = {"mss"} | ({"sounddevice", "faster_whisper"} if os.environ.get("SKYDOCK_REQUIRE_VOICE") else set())
        for mod in ("mss", "sounddevice", "faster_whisper"):
            try:
                __import__(mod); report.append(f"module {mod}: OK")
            except Exception as e:  # noqa: BLE001
                report.append(f"module {mod}: absent ({type(e).__name__})")
                ok &= mod not in required   # la capture est indispensable ; la voix l'est si le build doit l'inclure
        engine.shutdown()
    except Exception as exc:  # noqa: BLE001
        ok = False
        report.append(f"EXCEPTION {type(exc).__name__}: {exc}")
    report.append("RESULTAT: " + ("OK" if ok else "ECHEC"))
    Path(out_path).write_text("\n".join(report), encoding="utf-8")
    return 0 if ok else 1
