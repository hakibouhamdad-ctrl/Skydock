"""Fenêtre principale. Fermer la croix la masque : le moteur et l'Island ne sont jamais interrompus."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from .. import paths
from ..core.orchestrator import Orchestrator
from ..island.island_controller import IslandController
from .assistant import AssistantPage
from .components.styles import QSS
from .dashboard import DashboardPage
from .history import HistoryPage
from .models_page import ModelsPage
from .settings import SettingsPage
from .tasks import TasksPage

PAGES = [("home", "Accueil"), ("assistant", "Assistant"), ("tasks", "Tâches"), ("models", "Modèles IA"),
         ("settings", "Paramètres"), ("history", "Historique")]


class MainWindow(QMainWindow):
    closed_to_tray = pyqtSignal()

    def __init__(self, orch: Orchestrator, island_ctl: IslandController, open_island_dialog, show_onboarding) -> None:
        super().__init__()
        self.orch = orch
        self.setWindowTitle("Skydock"); self.setWindowIcon(QIcon(str(paths.asset("skydock.png"))))
        self.setMinimumSize(1000, 680); self.resize(1120, 740)
        self.setStyleSheet(QSS)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)      # libère la RAM à la fermeture ; recréée à la demande
        root = QWidget(); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QWidget(); side.setObjectName("sidebar"); side.setFixedWidth(220)
        sv = QVBoxLayout(side); sv.setContentsMargins(12, 16, 12, 12); sv.setSpacing(4)
        brand = QLabel("Skydock"); brand.setObjectName("brand"); sv.addWidget(brand)
        self.stack = QStackedWidget()
        self.pages = {"home": DashboardPage(orch), "assistant": AssistantPage(orch), "tasks": TasksPage(orch), "models": ModelsPage(orch),
                      "settings": SettingsPage(orch, island_ctl, open_island_dialog, show_onboarding), "history": HistoryPage(orch)}
        self.buttons: dict[str, QPushButton] = {}
        grp = QButtonGroup(self); grp.setExclusive(True)
        for key, label in PAGES:
            b = QPushButton(label); b.setObjectName("nav"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, k=key: self.show_page(k)); grp.addButton(b); sv.addWidget(b)
            self.buttons[key] = b; self.stack.addWidget(self.pages[key])
        sv.addStretch(1)
        self.footer = QLabel(); self.footer.setObjectName("muted"); self.footer.setWordWrap(True); sv.addWidget(self.footer)
        h.addWidget(side); h.addWidget(self.stack, 1)
        dash: DashboardPage = self.pages["home"]
        dash.navigate.connect(lambda t: (self.pages["assistant"].analyze() if t == "analyze" else open_island_dialog() if t == "island" else None)
                              if t in ("analyze", "island") else self.show_page(t))
        for sig in (orch.engine.state_changed, orch.models.changed):
            sig.connect(lambda *_: self._footer())
        self._footer(); self.show_page("home")

    def show_page(self, key: str) -> None:
        self.stack.setCurrentWidget(self.pages[key]); self.buttons[key].setChecked(True)
        if key == "analyze":
            return
        if key == "assistant":
            self.pages["assistant"].input.setFocus()

    def _footer(self) -> None:
        from ..island.island_states import STATE_META
        self.footer.setText(f"{STATE_META[self.orch.engine.state].label}\n{self.orch.models.display_label() or 'Aucun modèle'}")

    def closeEvent(self, e: QCloseEvent) -> None:  # noqa: N802
        """La croix ne quitte PAS Skydock : la fenêtre disparaît, tout le reste continue."""
        self.closed_to_tray.emit()
        super().closeEvent(e)
