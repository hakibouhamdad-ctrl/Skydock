"""Assistant de premier lancement en 7 étapes."""
from __future__ import annotations

from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QRadioButton, QStackedWidget,
                             QVBoxLayout, QWidget)

from ..config import PRESET_LABELS, PRESETS, apply_preset
from ..core.orchestrator import Orchestrator
from ..island.island_controller import IslandController
from .components.widgets import StatusPill, button, h1, h2, hbox, muted
from .model_panels import ApiPanel, OllamaPanel
from .settings import OBS_MODES


class OnboardingWizard(QDialog):
    TITLES = ["Bienvenue dans Skydock", "Comment voulez-vous utiliser l'IA ?", "Configurez votre modèle", "Autorisations",
              "Votre Dynamic Island", "Choisissez son style", "Tout est prêt"]

    def __init__(self, orch: Orchestrator, island_ctl: IslandController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.orch, self.ctl, self.s = orch, island_ctl, orch.settings
        self.setWindowTitle("Skydock — Configuration initiale"); self.setMinimumSize(720, 560)
        v = QVBoxLayout(self); v.setContentsMargins(28, 24, 28, 20)
        self.title = h1(""); v.addWidget(self.title)
        self.stack = QStackedWidget(); v.addWidget(self.stack, 1)
        self.stack.addWidget(self._p_welcome()); self.stack.addWidget(self._p_mode()); self.model_page = QWidget(); self.stack.addWidget(self.model_page)
        self.stack.addWidget(self._p_perms()); self.stack.addWidget(self._p_island()); self.stack.addWidget(self._p_style())
        self.final = QWidget(); self.stack.addWidget(self.final)
        self.btn_back, self.btn_next = button("Précédent"), button("Suivant", primary=True)
        self.btn_skip = button("Passer")
        v.addLayout(hbox(self.btn_skip, self.btn_back, self.btn_next, stretch_end=False))
        self.btn_back.clicked.connect(lambda: self.go(self.stack.currentIndex() - 1)); self.btn_next.clicked.connect(self._next)
        self.btn_skip.clicked.connect(self._finish)
        self.go(0)

    def _page(self, *widgets) -> QWidget:
        w = QWidget(); l = QVBoxLayout(w)
        for x in widgets:
            l.addWidget(x) if isinstance(x, QWidget) else l.addLayout(x)
        l.addStretch(1); return w

    def _p_welcome(self):
        return self._page(h2("Un assistant qui voit votre écran et agit pour vous."),
                          muted("Skydock observe l'écran, comprend ce qui s'y passe, utilise clavier et souris, puis vérifie le résultat. "
                                "Vous gardez le contrôle : Stop et Pause toujours accessibles, confirmation avant les actions sensibles, "
                                "indicateur visible dès que l'écran est observé."))

    def _p_mode(self):
        self.r_ollama = QRadioButton("Ollama — local (recommandé pour la confidentialité) : rien ne quitte votre PC")
        self.r_api = QRadioButton("API — fournisseur en ligne : vos captures lui sont envoyées")
        g = QButtonGroup(self); g.addButton(self.r_ollama); g.addButton(self.r_api)
        (self.r_api if self.s.ai.mode == "api" else self.r_ollama).setChecked(True)
        return self._page(self.r_ollama, self.r_api, muted("Dans les deux cas, le modèle doit comprendre les images. Skydock le vérifie vraiment."))

    def _p_perms(self):
        self.obs = QComboBox()
        for val, text in OBS_MODES:
            self.obs.addItem(text, val)
        self.obs.setCurrentIndex(max(0, self.obs.findData(self.s.vision.observation_mode)))
        self.c_confirm = QCheckBox("Demander confirmation avant les actions sensibles"); self.c_confirm.setChecked(self.s.computer_use.confirm_sensitive)
        self.c_voice = QCheckBox("Autoriser la commande vocale (micro actif uniquement pendant l'écoute)"); self.c_voice.setChecked(self.s.voice.enabled)
        self.c_consent = QCheckBox("J'autorise l'envoi de captures d'écran au fournisseur API choisi"); self.c_consent.setChecked(self.s.privacy.api_screenshot_consent)
        self.c_startup = QCheckBox("Lancer Skydock au démarrage de Windows"); self.c_startup.setChecked(self.s.launch_on_startup)
        self.consent_note = muted("Obligatoire en mode API ; sans objet en mode Ollama.")
        return self._page(QLabel("Observation de l'écran :"), self.obs, self.c_confirm, self.c_voice, self.c_consent, self.consent_note, self.c_startup)

    def _p_island(self):
        demo = button("Voir la Dynamic Island se développer"); demo.clicked.connect(lambda: self.ctl.island.toggle_expanded())
        return self._page(h2("La Dynamic Island reste en haut de l'écran."),
                          muted("Compacte au repos, elle affiche l'état de Skydock (écoute, réflexion, travail, pause, succès, erreur). "
                                "Cliquez dessus pour la développer : saisir une instruction, dicter, mettre en pause, arrêter. "
                                "Vous pouvez la déplacer et la personnaliser entièrement."), demo)

    def _p_style(self):
        self.styles = QButtonGroup(self); row = QHBoxLayout()
        for key in PRESETS:
            b = button(PRESET_LABELS[key]); b.setCheckable(True); self.styles.addButton(b)
            b.clicked.connect(lambda _c=False, k=key: self.ctl.apply_island_config(apply_preset(self.s.island, k)))
            if self.s.island.preset == key:
                b.setChecked(True)
            row.addWidget(b)
        return self._page(muted("Choisissez une configuration : l'Island change immédiatement."), row)

    # ------------------------------------------------------------------ navigation
    def go(self, i: int) -> None:
        i = max(0, min(self.stack.count() - 1, i))
        if i == 2:
            self._build_model_page()
        if i == 3:
            self.c_consent.setEnabled(self.s.ai.mode == "api")
        if i == 6:
            self._build_final()
        self.stack.setCurrentIndex(i); self.title.setText(self.TITLES[i])
        self.btn_back.setEnabled(i > 0); self.btn_next.setText("Terminer" if i == self.stack.count() - 1 else "Suivant")
        self.btn_skip.setVisible(i < self.stack.count() - 1)

    def _next(self) -> None:
        i = self.stack.currentIndex()
        if i == 1:
            self.orch.models.set_mode("api" if self.r_api.isChecked() else "ollama"); self.orch.apply_settings()
        elif i == 3:
            self.s.vision.observation_mode = self.obs.currentData(); self.s.computer_use.confirm_sensitive = self.c_confirm.isChecked()
            self.s.voice.enabled = self.c_voice.isChecked(); self.s.launch_on_startup = self.c_startup.isChecked()
            if self.s.ai.mode == "api":
                self.s.privacy.api_screenshot_consent = self.c_consent.isChecked()
            self.orch.apply_settings()
        if i == self.stack.count() - 1:
            self._finish()
        else:
            self.go(i + 1)

    def _build_model_page(self) -> None:
        old = self.model_page.layout()
        if old is not None:
            QWidget().setLayout(old)
        l = QVBoxLayout(self.model_page)
        panel = ApiPanel(self.orch) if self.s.ai.mode == "api" else OllamaPanel(self.orch)
        l.addWidget(panel)
        if self.s.ai.mode == "ollama":
            self.orch.models.refresh()

    def _build_final(self) -> None:
        old = self.final.layout()
        if old is not None:
            QWidget().setLayout(old)
        l = QVBoxLayout(self.final)
        ok, why = self.orch.readiness()
        l.addLayout(hbox(StatusPill("Prêt" if ok else "Presque prêt", "ok" if ok else "warn")))
        l.addWidget(muted("Skydock est prêt à fonctionner." if ok else f"Il reste une étape : {why}\nVous pourrez la terminer dans « Modèles IA »."))
        l.addStretch(1)

    def _finish(self) -> None:
        self.s.first_run_done = True; self.orch.apply_settings(); self.accept()
