"""Panneaux Ollama / API réutilisés par la page « Modèles IA », les paramètres et l'assistant de démarrage."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHeaderView, QLabel, QLineEdit,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..ai.api_provider import PRESETS
from ..ai.model_manager import ModelManager
from ..ai.vision_capabilities import VisionState
from ..core.orchestrator import Orchestrator
from .components.styles import ERR, OK, WARN
from .components.widgets import StatusPill, button, hbox, muted

VISION_COLOR = {VisionState.VERIFIED: OK, VisionState.DECLARED: OK, VisionState.UNKNOWN: WARN,
                VisionState.TEXT_ONLY: ERR, VisionState.FAILED: ERR}


def fmt_size(n: int) -> str:
    if n <= 0:
        return "—"
    return f"{n / 1e9:.1f} Go" if n >= 1e9 else f"{n / 1e6:.0f} Mo"


class OllamaPanel(QWidget):
    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch, self.models = orch, orch.models
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.url = QLineEdit(orch.settings.ai.ollama_url); self.url.setPlaceholderText("http://127.0.0.1:11434")
        self.btn_refresh = button("Détecter / actualiser", primary=True)
        v.addLayout(hbox(QLabel("Adresse d'Ollama"), self.url, self.btn_refresh))
        self.status = StatusPill("Non testé", "idle"); self.status_text = muted("")
        v.addLayout(hbox(self.status, self.status_text, stretch_end=False))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Modèle", "Taille", "Vision (capture d'écran)", "En mémoire"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide(); self.table.setMinimumHeight(150)
        v.addWidget(self.table)
        self.warn = muted(""); v.addWidget(self.warn)
        self.btn_use = button("Utiliser ce modèle", primary=True); self.btn_test = button("Tester la vision")
        v.addLayout(hbox(self.btn_use, self.btn_test, stretch_end=True))
        self.url.editingFinished.connect(self._url_changed)
        self.btn_refresh.clicked.connect(self._refresh)
        self.btn_use.clicked.connect(self._use)
        self.btn_test.clicked.connect(self._test)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        self.models.changed.connect(self.update_view)
        self.update_view()

    def _url_changed(self) -> None:
        t = self.url.text().strip().rstrip("/")
        if t and t != self.orch.settings.ai.ollama_url:
            self.orch.settings.ai.ollama_url = t
            self.orch.apply_settings(); self.models.refresh()

    def _refresh(self) -> None:
        self._url_changed(); self.models.set_mode("ollama"); self.models.refresh()

    def _selected(self) -> str:
        r = self.table.currentRow()
        return self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) if r >= 0 and self.table.item(r, 0) else ""

    def _use(self) -> None:
        name = self._selected()
        if not name:
            return
        self.models.set_mode("ollama"); self.models.select_model(name); self.orch.apply_settings()
        vs = self.models.vision_state(name)
        self.warn.setText("" if vs.usable else f"⚠ « {name} » : {vs.label}. Skydock ne pourra pas piloter l'écran avec ce modèle.")

    def _test(self) -> None:
        name = self._selected() or self.models.model_name
        if name:
            self.models.set_mode("ollama"); self.models.select_model(name); self.models.verify_vision_async(name)
            self.orch.apply_settings()

    def _sel_changed(self) -> None:
        name = self._selected()
        self.btn_use.setEnabled(bool(name)); self.btn_test.setEnabled(bool(name) and self.models.connected_ok())

    def update_view(self) -> None:
        st, ours = self.models.status, self.models.mode == "ollama"
        if not ours:
            self.status.set("Mode API actif", "idle"); self.status_text.setText("Passez en mode Ollama pour utiliser un modèle local.")
        else:
            kind = "idle" if st.connected is None else "ok" if st.connected else "err"
            self.status.set("Connecté" if st.connected else "Déconnecté" if st.connected is False else "Non testé", kind)
            self.status_text.setText(st.message + (f"  (Ollama {st.version})" if st.version and st.connected else ""))
        sel = self.models.model_name if ours else ""
        self.table.setRowCount(0)
        for m in (st.models if ours else []):
            r = self.table.rowCount(); self.table.insertRow(r)
            vs = self.models.vision_state(m.name)
            name_item = QTableWidgetItem(("✓ " if m.name == sel else "") + m.name + (f"  · {m.details}" if m.details else ""))
            name_item.setData(Qt.ItemDataRole.UserRole, m.name)
            vis = QTableWidgetItem(vs.label); vis.setForeground(__import__("PyQt6.QtGui", fromlist=["QColor"]).QColor(VISION_COLOR[vs]))
            for c, it in enumerate((name_item, QTableWidgetItem(fmt_size(m.size_bytes)), vis,
                                    QTableWidgetItem("chargé" if m.loaded else "—"))):
                self.table.setItem(r, c, it)
        for r in range(self.table.rowCount()):
            if self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) == sel:
                self.table.selectRow(r)
        self._sel_changed()
        self.btn_refresh.setEnabled(not st.busy)


class ApiPanel(QWidget):
    def __init__(self, orch: Orchestrator) -> None:
        super().__init__()
        self.orch, self.models, self.s = orch, orch.models, orch.settings
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        self.provider = QComboBox()
        for k, (label, _b, _f) in PRESETS.items():
            self.provider.addItem(label, k)
        self.provider.setCurrentIndex(max(0, self.provider.findData(self.s.ai.api_provider)))
        self.base = QLineEdit(self.s.ai.api_base_url); self.base.setPlaceholderText("URL de base (fournisseur personnalisé)")
        v.addLayout(hbox(QLabel("Fournisseur"), self.provider, self.base))
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.EchoMode.Password); self.key.setPlaceholderText("Clé API")
        self.btn_save_key = button("Enregistrer la clé"); self.btn_del_key = button("Supprimer la clé", danger=True)
        v.addLayout(hbox(self.key, self.btn_save_key, self.btn_del_key))
        self.key_state = muted("")
        v.addWidget(self.key_state)
        self.model = QComboBox(); self.model.setEditable(True)
        self.model.setCurrentText(self.s.ai.api_model)
        self.btn_conn = button("Tester la connexion", primary=True); self.btn_use = button("Utiliser ce modèle")
        self.btn_vision = button("Tester la vision")
        v.addLayout(hbox(QLabel("Modèle"), self.model, self.btn_conn))
        v.addLayout(hbox(self.btn_use, self.btn_vision, stretch_end=True))
        self.status = StatusPill("Non testé", "idle"); self.status_text = muted("")
        v.addLayout(hbox(self.status, self.status_text))
        self.vision_label = muted(""); v.addWidget(self.vision_label)
        self.consent = QCheckBox("J'autorise l'envoi de captures de mon écran à ce fournisseur via Internet")
        self.consent.setChecked(self.s.privacy.api_screenshot_consent)
        v.addWidget(self.consent)
        v.addWidget(muted("Mode API : chaque étape envoie une capture de votre écran au fournisseur choisi. "
                          "Utilisez le mode Ollama pour que rien ne quitte votre PC."))
        self.provider.activated.connect(lambda _i: self._provider_changed())
        self.base.editingFinished.connect(self._base_changed)
        self.btn_save_key.clicked.connect(self._save_key); self.btn_del_key.clicked.connect(self._del_key)
        self.btn_conn.clicked.connect(self._test_conn); self.btn_use.clicked.connect(self._use)
        self.btn_vision.clicked.connect(self._test_vision)
        self.consent.toggled.connect(self._consent)
        self.models.changed.connect(self.update_view)
        self.update_view()

    def _prov(self) -> str:
        return self.provider.currentData()

    def _provider_changed(self) -> None:
        self.s.ai.api_provider = self._prov(); self.models.status.models = []; self.models.status.connected = None
        self.models.set_mode("api"); self.orch.apply_settings(); self.update_view()

    def _base_changed(self) -> None:
        self.s.ai.api_base_url = self.base.text().strip(); self.orch.apply_settings()

    def _save_key(self) -> None:
        k = self.key.text().strip()
        if not k:
            return
        ok = self.models.keys.set_key(self._prov(), k)
        self.key.clear()
        self.key_state.setText("Clé enregistrée (chiffrée par Windows)." if ok else
                               "⚠ Chiffrement indisponible sur ce système : la clé n'a PAS été enregistrée.")
        self.update_view(); self.orch.rebuild_runner()

    def _del_key(self) -> None:
        self.models.keys.delete_key(self._prov()); self.update_view(); self.orch.rebuild_runner()

    def _test_conn(self) -> None:
        self._base_changed(); self.s.ai.api_provider = self._prov(); self.models.set_mode("api"); self.models.refresh()

    def _use(self) -> None:
        name = self.model.currentText().strip()
        if name:
            self.s.ai.api_provider = self._prov(); self.models.set_mode("api"); self.models.select_model(name)
            self.orch.apply_settings()

    def _test_vision(self) -> None:
        self._use(); self.models.verify_vision_async()

    def _consent(self, v: bool) -> None:
        self.s.privacy.api_screenshot_consent = v; self.orch.apply_settings()

    def update_view(self) -> None:
        st, ours = self.models.status, self.models.mode == "api"
        k = self.models.keys.get_key(self._prov()) if self.models.keys.has_key(self._prov()) else None
        if k:
            self.key_state.setText("Clé enregistrée : " + self.models.keys.mask(k))
        elif not self.key_state.text().startswith("⚠"):
            self.key_state.setText("Aucune clé enregistrée pour ce fournisseur.")
        self.btn_del_key.setEnabled(self.models.keys.has_key(self._prov()))
        if ours:
            kind = "idle" if st.connected is None else "ok" if st.connected else "err"
            self.status.set("Connecté" if st.connected else "Déconnecté" if st.connected is False else "Non testé", kind)
            self.status_text.setText(st.message)
            cur = self.model.currentText()
            names = [m.name for m in st.models]
            if names and names != [self.model.itemText(i) for i in range(self.model.count())]:
                self.model.clear(); self.model.addItems(names); self.model.setCurrentText(cur or self.s.ai.api_model)
        else:
            self.status.set("Mode Ollama actif", "idle"); self.status_text.setText("")
        vs = self.models.vision_state(self.s.ai.api_model) if (ours and self.s.ai.api_model) else None
        self.vision_label.setText(f"Vision de « {self.s.ai.api_model} » : {vs.label}" if vs else "")
        self.btn_conn.setEnabled(not st.busy); self.btn_vision.setEnabled(not st.busy)
