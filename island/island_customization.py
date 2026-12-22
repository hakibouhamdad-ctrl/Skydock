"""Fenêtre de personnalisation de l'Island : aperçu en direct, presets, réinitialisation."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox,
                             QHBoxLayout, QLabel, QPushButton, QScrollArea, QSlider, QSpinBox,
                             QVBoxLayout, QWidget)

from ..config import (LAYOUTS, PRESET_LABELS, PRESETS, STATE_ANIMATIONS, STATES, IslandConfig, apply_preset)
from ..core.states import AgentState
from .island_controller import IslandController
from .island_states import STATE_META

LAYOUT_LABELS = {"icon_left": "Icône à gauche", "icon_right": "Icône à droite", "centered": "Centré"}
ANIM_LABELS = {"none": "Aucune", "breathe": "Respiration", "pulse": "Pulsation", "bars": "Barres",
               "dots": "Points", "orbit": "Orbite", "spinner": "Cercle", "sweep": "Balayage",
               "blink": "Clignotement", "check": "Coche animée", "shake": "Secousse"}


class IslandCustomizationDialog(QDialog):
    """Chaque modification s'applique immédiatement à l'Island (aperçu). OK enregistre, Annuler restaure."""

    def __init__(self, controller: IslandController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Skydock — Personnalisation de la Dynamic Island")
        self.setMinimumWidth(560)
        self._ctl = controller
        self._original = controller.island.config.copy()
        self._cfg = controller.island.config.copy()
        self._loading = False
        self._w: dict[str, QWidget] = {}

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Configuration prédéfinie :"))
        self._preset = QComboBox()
        for k in PRESETS:
            self._preset.addItem(PRESET_LABELS[k], k)
        self._preset.addItem("Personnalisée", "custom")
        self._preset.activated.connect(self._on_preset)
        top.addWidget(self._preset, 1)
        reset = QPushButton("Valeurs par défaut"); reset.clicked.connect(self._reset)
        top.addWidget(reset)
        root.addLayout(top)

        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        inner = QWidget(); col = QVBoxLayout(inner)
        col.addWidget(self._group_appearance()); col.addWidget(self._group_behavior()); col.addWidget(self._group_states())
        col.addStretch(1)
        scroll.setWidget(inner); scroll.setMinimumHeight(380)
        root.addWidget(scroll, 1)

        prev = QHBoxLayout(); prev.addWidget(QLabel("Aperçu en direct de l'état :"))
        self._preview_state = QComboBox(); self._preview_state.addItem("État réel de Skydock", None)
        for s in AgentState:
            self._preview_state.addItem(STATE_META[s].label, s)
        self._preview_state.currentIndexChanged.connect(self._on_preview_state)
        prev.addWidget(self._preview_state, 1)
        expand = QPushButton("Développer / réduire"); expand.clicked.connect(controller.island.toggle_expanded)
        prev.addWidget(expand)
        root.addLayout(prev)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept); buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._load()

    # ------------------------------------------------------------------ construction
    def _spin(self, key: str, lo: int, hi: int, suffix: str = " px") -> QSpinBox:
        sp = QSpinBox(); sp.setRange(lo, hi); sp.setSuffix(suffix)
        sp.valueChanged.connect(lambda v, k=key: self._set(k, v)); self._w[key] = sp
        return sp

    def _check(self, key: str, text: str) -> QCheckBox:
        cb = QCheckBox(text); cb.toggled.connect(lambda v, k=key: self._set(k, v)); self._w[key] = cb
        return cb

    def _group_appearance(self) -> QGroupBox:
        g = QGroupBox("Apparence"); f = QFormLayout(g)
        f.addRow(self._check("notch_mode", "Mode encoche (collée au bord supérieur de l'écran)"))
        f.addRow("Largeur compacte", self._spin("compact_width", 100, 600))
        f.addRow("Hauteur compacte", self._spin("compact_height", 26, 90))
        f.addRow("Largeur développée", self._spin("expanded_width", 360, 900))
        f.addRow("Hauteur développée", self._spin("expanded_height", 150, 500))
        rad = QSlider(Qt.Orientation.Horizontal); rad.setRange(0, 100)
        rad.valueChanged.connect(lambda v: self._set("corner_radius", v)); self._w["corner_radius"] = rad
        f.addRow("Arrondi des coins", rad)
        f.addRow("Décalage horizontal", self._spin("offset_x", -3000, 3000))
        f.addRow("Décalage vertical", self._spin("offset_y", 0, 1500))
        f.addRow("Écran (index)", self._spin("monitor_index", 0, 8, ""))
        f.addRow("Taille des icônes", self._spin("icon_size", 10, 40))
        f.addRow("Taille du texte", self._spin("font_size", 7, 20, " pt"))
        op = QSlider(Qt.Orientation.Horizontal); op.setRange(20, 100)
        op.valueChanged.connect(lambda v: self._set("secondary_opacity", v)); self._w["secondary_opacity"] = op
        f.addRow("Opacité du texte secondaire", op)
        lay = QComboBox()
        for k in LAYOUTS:
            lay.addItem(LAYOUT_LABELS[k], k)
        lay.activated.connect(lambda _i: self._set("layout", lay.currentData())); self._w["layout"] = lay
        f.addRow("Disposition", lay)
        f.addRow(self._check("animations_enabled", "Animations activées"))
        note = QLabel("Le fond de l'Island reste toujours noir pur (#000000)."); note.setEnabled(False)
        f.addRow(note)
        return g

    def _group_behavior(self) -> QGroupBox:
        g = QGroupBox("Comportement"); f = QFormLayout(g)
        f.addRow(self._check("always_visible", "Toujours visible (sinon : uniquement pendant les activités)"))
        f.addRow(self._check("expand_on_click", "Développer au clic"))
        f.addRow(self._check("auto_expand_on_task", "Développer automatiquement pendant les tâches"))
        f.addRow(self._check("auto_collapse", "Revenir automatiquement à l'état compact"))
        f.addRow("Délai avant retour", self._spin("auto_collapse_seconds", 2, 120, " s"))
        nd = QSpinBox(); nd.setRange(1, 30); nd.setSuffix(" s")
        nd.valueChanged.connect(lambda v: self._set("notification_duration_ms", v * 1000)); self._w["notification_duration_ms"] = nd
        f.addRow("Durée d'affichage des notifications", nd)
        f.addRow(self._check("draggable", "Déplaçable à la souris"))
        f.addRow(self._check("expand_on_hover", "Développer au survol de la souris"))
        f.addRow(self._check("collapse_on_leave", "Se replier quand le curseur s'éloigne"))
        f.addRow(self._check("show_model", "Afficher le modèle utilisé"))
        f.addRow(self._check("show_progress", "Afficher la progression"))
        f.addRow(self._check("show_preview", "Afficher l'aperçu de l'activité"))
        f.addRow(self._check("show_quick_settings", "Afficher l'accès aux paramètres rapides"))
        return g

    def _group_states(self) -> QGroupBox:
        g = QGroupBox("États"); f = QFormLayout(g)
        self._anim_boxes: dict[str, QComboBox] = {}
        self._text_boxes: dict[str, QCheckBox] = {}
        for key in STATES:
            label = STATE_META[AgentState(key)].label
            row = QHBoxLayout()
            cb = QComboBox()
            for a in STATE_ANIMATIONS[key]:
                cb.addItem(ANIM_LABELS.get(a, a), a)
            cb.activated.connect(lambda _i, k=key, c=cb: self._set_state_style(k, "animation", c.currentData()))
            tx = QCheckBox("Texte"); tx.toggled.connect(lambda v, k=key: self._set_state_style(k, "show_text", v))
            row.addWidget(cb, 1); row.addWidget(tx)
            self._anim_boxes[key], self._text_boxes[key] = cb, tx
            f.addRow(label, row)
        return g

    # ------------------------------------------------------------------ logique
    def _load(self) -> None:
        self._loading = True
        c = self._cfg
        for k, w in self._w.items():
            v = getattr(c, k)
            if isinstance(w, QSpinBox):
                w.setValue(v // 1000 if k == "notification_duration_ms" else v)
            elif isinstance(w, QSlider):
                w.setValue(v)
            elif isinstance(w, QCheckBox):
                w.setChecked(v)
            elif isinstance(w, QComboBox):
                w.setCurrentIndex(max(0, w.findData(v)))
        for key in STATES:
            st = c.state_styles[key]
            self._anim_boxes[key].setCurrentIndex(max(0, self._anim_boxes[key].findData(st["animation"])))
            self._text_boxes[key].setChecked(st["show_text"])
        self._preset.setCurrentIndex(max(0, self._preset.findData(c.preset if c.preset in PRESETS else "custom")))
        self._loading = False

    def _push(self) -> None:
        self._cfg.validate()
        self._ctl.apply_island_config(self._cfg, persist=False)

    def _set(self, key: str, value) -> None:
        if self._loading:
            return
        setattr(self._cfg, key, value); self._cfg.preset = "custom"
        self._preset.setCurrentIndex(self._preset.findData("custom"))
        self._push()

    def _set_state_style(self, state: str, field: str, value) -> None:
        if self._loading:
            return
        self._cfg.state_styles[state][field] = value; self._cfg.preset = "custom"
        self._preset.setCurrentIndex(self._preset.findData("custom"))
        self._push()

    def _on_preset(self, _i: int) -> None:
        name = self._preset.currentData()
        if name in PRESETS:
            self._cfg = apply_preset(self._cfg, name)
            self._load(); self._push()

    def _reset(self) -> None:
        d = IslandConfig()
        d.monitor_index = self._cfg.monitor_index
        self._cfg = d.validate(); self._cfg.preset = "classic"
        self._load(); self._push()

    def _on_preview_state(self, _i: int) -> None:
        self._ctl.begin_preview(self._preview_state.currentData())

    def _accept(self) -> None:
        self._ctl.begin_preview(None)
        self._ctl.apply_island_config(self._cfg, persist=True)
        self.accept()

    def reject(self) -> None:
        self._ctl.begin_preview(None)
        self._ctl.apply_island_config(self._original, persist=False)
        super().reject()
