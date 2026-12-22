from __future__ import annotations

from PyQt6.QtWidgets import QButtonGroup, QRadioButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from ..core.orchestrator import Orchestrator
from .components.widgets import Card, StatusPill, h2, hbox, muted, page_container
from .model_panels import ApiPanel, OllamaPanel


class ModelsPage(QWidget):
    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch = orch
        page, v = page_container("Modèles IA", "Skydock a besoin d'un modèle capable de comprendre les images (vision) pour piloter l'écran.")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        self.r_ollama = QRadioButton("Ollama — local, hors ligne, vos captures restent sur ce PC")
        self.r_api = QRadioButton("API — fournisseur en ligne (les captures lui sont envoyées)")
        grp = QButtonGroup(self); grp.addButton(self.r_ollama); grp.addButton(self.r_api)
        v.addWidget(self.r_ollama); v.addWidget(self.r_api)
        self.stack = QStackedWidget()
        self.ollama, self.api = OllamaPanel(orch), ApiPanel(orch)
        c1, c2 = Card(), Card(); c1.lay.addWidget(self.ollama); c2.lay.addWidget(self.api)
        self.stack.addWidget(c1); self.stack.addWidget(c2)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(self.stack); v.addWidget(sc, 1)
        self.ready = StatusPill(); self.ready_text = muted("")
        v.addLayout(hbox(self.ready, self.ready_text))
        (self.r_api if orch.settings.ai.mode == "api" else self.r_ollama).setChecked(True)
        self.r_ollama.toggled.connect(lambda on: on and self._mode("ollama")); self.r_api.toggled.connect(lambda on: on and self._mode("api"))
        orch.readiness_changed.connect(self._update); self._update()

    def _mode(self, mode: str) -> None:
        self.orch.models.set_mode(mode); self.orch.apply_settings()
        if mode == "ollama" or self.orch.models.keys.has_key(self.orch.settings.ai.api_provider):
            self.orch.models.refresh()
        self._update()

    def _update(self) -> None:
        api = self.orch.settings.ai.mode == "api"
        self.stack.setCurrentIndex(1 if api else 0)
        ok, why = self.orch.readiness()
        self.ready.set("Prêt" if ok else "Pas encore prêt", "ok" if ok else "warn")
        self.ready_text.setText(f"Modèle actif : {self.orch.models.display_label()}" if ok else why)
