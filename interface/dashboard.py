from __future__ import annotations

import getpass
import time
from datetime import datetime

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import QGridLayout, QLabel, QListWidget, QVBoxLayout, QWidget

from ..core.orchestrator import Orchestrator
from ..core.states import AgentState
from ..island.island_states import STATE_META
from .components.widgets import Card, StatusPill, button, h2, hbox, muted, page_container

KIND = {AgentState.IDLE: "idle", AgentState.LISTENING: "info", AgentState.THINKING: "info", AgentState.WORKING: "info",
        AgentState.PAUSED: "warn", AgentState.SUCCESS: "ok", AgentState.ERROR: "err"}
STATUS_FR = {"pending": "en attente", "running": "en cours", "paused": "en pause", "done": "terminée",
             "failed": "échouée", "cancelled": "interrompue"}


def greeting() -> str:
    h = datetime.now().hour
    try:
        user = getpass.getuser().capitalize()
    except Exception:  # noqa: BLE001
        user = ""
    return f"{'Bonjour' if 5 <= h < 18 else 'Bonsoir'}{(' ' + user) if user else ''}"


class DashboardPage(QWidget):
    navigate = pyqtSignal(str)

    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch = orch
        page, v = page_container(greeting(), "Voici l'état réel de Skydock.")
        self.title = page.findChild(QLabel, "h1")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        self.banner = Card(); self.banner_pill = StatusPill(); self.banner_text = muted("")
        self.banner.lay.addLayout(hbox(self.banner_pill, self.banner_text, stretch_end=False))
        v.addWidget(self.banner)
        grid = QGridLayout(); grid.setSpacing(12)
        self.c_state, self.c_model, self.c_conn, self.c_task = (self._stat("État de Skydock"), self._stat("Modèle IA"),
                                                                 self._stat("Connexion"), self._stat("Tâche actuelle"))
        for i, c in enumerate((self.c_state, self.c_model, self.c_conn, self.c_task)):
            grid.addWidget(c[0], i // 2, i % 2)
        v.addLayout(grid)
        card = Card(); card.lay.addWidget(h2("Dernières activités"))
        self.recent = QListWidget(); self.recent.setMinimumHeight(110); card.lay.addWidget(self.recent)
        v.addWidget(card, 1)
        row = hbox(stretch_end=True)
        for text, target, primary in (("Nouvelle instruction", "assistant", True), ("Analyser l'écran", "analyze", False),
                                      ("Modèles IA", "models", False), ("Personnaliser l'Island", "island", False),
                                      ("Paramètres", "settings", False)):
            b = button(text, primary=primary); b.clicked.connect(lambda _c=False, t=target: self.navigate.emit(t)); row.addWidget(b)
        v.addLayout(row)
        for sig in (orch.engine.state_changed, orch.engine.task_changed):
            sig.connect(lambda *_: self.refresh())
        orch.models.changed.connect(self.refresh); orch.readiness_changed.connect(self.refresh)
        self.refresh()

    def _stat(self, label: str):
        card = Card(); card.lay.setSpacing(4)
        card.lay.addWidget(muted(label)); val = QLabel("—"); val.setObjectName("h2"); val.setWordWrap(True)
        card.lay.addWidget(val)
        return card, val

    def refresh(self) -> None:
        o, e, m = self.orch, self.orch.engine, self.orch.models
        ok, why = o.readiness()
        self.banner_pill.set("Prêt" if ok else "Configuration requise", "ok" if ok else "warn")
        self.banner_text.setText("Skydock peut observer l'écran et exécuter des tâches." if ok else why)
        meta = STATE_META[e.state]
        self.c_state[1].setText(meta.label)
        self.c_state[1].setToolTip(e.detail)
        self.c_model[1].setText(m.display_label() or "Aucun modèle sélectionné")
        st = m.status
        self.c_conn[1].setText("Connecté" if st.connected else "Déconnecté" if st.connected is False else "Non testé")
        tasks = e.tasks.list(8)
        active = next((t for t in tasks if t.status.active), None)
        self.c_task[1].setText(active.instruction[:90] if active else "Aucune")
        self.recent.clear()
        for t in tasks[:6]:
            self.recent.addItem(f"{datetime.fromtimestamp(t.created_at):%d/%m %H:%M}   {t.instruction[:70]}   — {STATUS_FR[t.status.value]}")
        if not tasks:
            self.recent.addItem("Aucune activité pour le moment.")
