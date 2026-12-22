"""Icône de zone de notification Windows et son menu."""
from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from .. import paths


class TrayManager(QObject):
    open_main = pyqtSignal()
    open_settings = pyqtSignal()
    toggle_island = pyqtSignal()
    toggle_pause = pyqtSignal()
    open_island_settings = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.icon = QSystemTrayIcon(QIcon(str(paths.asset("skydock.png"))), self)
        self.icon.setToolTip("Skydock")
        self.menu = QMenu()
        self._add("Ouvrir Skydock", self.open_main.emit)
        self.menu.addSeparator()
        self.act_island = self._add("Masquer la Dynamic Island", self.toggle_island.emit)
        self.act_pause = self._add("Pause de l'agent", self.toggle_pause.emit)
        self.act_pause.setEnabled(False)
        self._add("Paramètres", self.open_settings.emit)
        self._add("Personnalisation de l'Island…", self.open_island_settings.emit)
        self.menu.addSeparator()
        self._add("Quitter complètement", self.quit_requested.emit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)

    def _add(self, text: str, slot) -> QAction:
        act = QAction(text, self.menu)
        act.triggered.connect(lambda _c=False: slot())
        self.menu.addAction(act)
        return act

    def _on_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.open_main.emit()
        elif reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_island.emit()

    def available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def show(self) -> None:
        self.icon.show()

    def set_island_visible(self, visible: bool) -> None:
        self.act_island.setText("Masquer la Dynamic Island" if visible else "Afficher la Dynamic Island")

    def set_pause_state(self, can_pause: bool, paused: bool) -> None:
        self.act_pause.setEnabled(can_pause)
        self.act_pause.setText("Reprendre l'agent" if paused else "Pause de l'agent")

    def notify(self, title: str, message: str, critical: bool = False) -> None:
        icon = QSystemTrayIcon.MessageIcon.Critical if critical else QSystemTrayIcon.MessageIcon.Information
        self.icon.showMessage(title, message, icon, 4000)

    def hide(self) -> None:
        self.icon.hide()
