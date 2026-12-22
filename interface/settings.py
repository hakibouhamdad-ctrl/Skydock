"""Page Paramètres : 14 sections, toutes persistantes et appliquées immédiatement."""
from __future__ import annotations

import platform
import shutil
import sys

from PyQt6.QtCore import QT_VERSION_STR, PYQT_VERSION_STR, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QLabel, QListWidget, QMessageBox, QScrollArea, QSpinBox,
                             QStackedWidget, QVBoxLayout, QWidget, QHBoxLayout)

from .. import APP_NAME, __version__, autostart, paths
from ..config import PRESET_LABELS, PRESETS, IslandConfig, apply_preset
from ..core.orchestrator import Orchestrator
from ..island.island_controller import IslandController
from ..voice import microphone_manager as mic
from ..voice.speech_recognition import faster_whisper_available
from .components.widgets import Card, StatusPill, button, h2, hbox, muted, page_container
from .model_panels import ApiPanel, OllamaPanel

SECTIONS = ["Général", "Intelligence artificielle", "Modèles locaux", "Fournisseurs API", "Dynamic Island", "Personnalisation",
            "Voix et microphone", "Vision et capture d'écran", "Computer Use", "Confidentialité", "Notifications",
            "Démarrage Windows", "Historique et stockage", "À propos"]
OBS_MODES = [("task", "Pendant les tâches (recommandé)"), ("demand", "À la demande (confirmation à chaque tâche)"),
             ("continuous", "Continue (indicateur permanent)")]


def dir_size(path) -> int:
    total = 0
    try:
        for p in path.rglob("*"):
            if p.is_file():
                total += p.stat().st_size
    except OSError:
        pass
    return total


def fmt(n: int) -> str:
    return f"{n / 1e6:.1f} Mo" if n >= 1e5 else f"{n / 1e3:.0f} Ko"


class SettingsPage(QWidget):
    def __init__(self, orch: Orchestrator, island_ctl: IslandController, open_island_dialog, show_onboarding) -> None:
        super().__init__()
        self.orch, self.s, self.ctl = orch, orch.settings, island_ctl
        self._open_island, self._onboarding = open_island_dialog, show_onboarding
        page, v = page_container("Paramètres", "Tout est enregistré automatiquement et appliqué immédiatement.")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(page)
        row = QHBoxLayout(); row.setSpacing(14)
        self.nav = QListWidget(); self.nav.setFixedWidth(230)
        self.stack = QStackedWidget()
        row.addWidget(self.nav); row.addWidget(self.stack, 1); v.addLayout(row, 1)
        builders = [self._general, self._ai, self._local, self._api, self._island, self._custom, self._voice, self._vision,
                    self._cu, self._privacy, self._notif, self._startup, self._storage, self._about]
        for name, build in zip(SECTIONS, builders):
            self.nav.addItem(name)
            sc = QScrollArea(); sc.setWidgetResizable(True)
            inner = QWidget(); lay = QVBoxLayout(inner); lay.setContentsMargins(0, 0, 8, 0); lay.setSpacing(10)
            lay.addWidget(h2(name)); build(lay); lay.addStretch(1)
            sc.setWidget(inner); self.stack.addWidget(sc)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex); self.nav.setCurrentRow(0)

    # ------------------------------------------------------------------ helpers de liaison
    def apply(self) -> None:
        self.orch.apply_settings()

    def _check(self, lay, obj, attr, text, island=False, hint="") -> QCheckBox:
        cb = QCheckBox(text); cb.setChecked(getattr(obj, attr))
        def on(v):
            setattr(obj, attr, v); self._commit(island)
        cb.toggled.connect(on); lay.addWidget(cb)
        if hint:
            lay.addWidget(muted(hint))
        return cb

    def _spin(self, lay, obj, attr, label, lo, hi, suffix="", island=False, scale=1) -> QSpinBox:
        sp = QSpinBox(); sp.setRange(lo, hi); sp.setSuffix(suffix); sp.setValue(getattr(obj, attr) // scale)
        def on(v):
            setattr(obj, attr, v * scale); self._commit(island)
        sp.valueChanged.connect(on); lay.addLayout(hbox(QLabel(label), sp, stretch_end=True)); return sp

    def _combo(self, lay, obj, attr, label, items, island=False) -> QComboBox:
        cb = QComboBox()
        for val, text in items:
            cb.addItem(text, val)
        cb.setCurrentIndex(max(0, cb.findData(getattr(obj, attr))))
        def on(_i):
            setattr(obj, attr, cb.currentData()); self._commit(island)
        cb.activated.connect(on); lay.addLayout(hbox(QLabel(label), cb, stretch_end=True)); return cb

    def _commit(self, island: bool) -> None:
        if island:
            self.s.island.preset = "custom"
            self.ctl.apply_island_config(self.s.island)
        else:
            self.apply()

    # ------------------------------------------------------------------ sections
    def _general(self, lay):
        lay.addWidget(muted("Langue de l'interface : Français (seule langue disponible dans cette version)."))
        b = button("Revoir l'assistant de configuration"); b.clicked.connect(self._onboarding); lay.addWidget(b)
        b2 = button("Ouvrir le dossier des données"); b2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_dir()))))
        lay.addWidget(b2)
        lay.addWidget(muted("Fermer la fenêtre avec la croix la réduit dans la zone de notification : Skydock, l'agent et la "
                            "Dynamic Island continuent de tourner. Seul « Quitter complètement » (icône de la zone de notification) arrête tout."))

    def _ai(self, lay):
        self._combo(lay, self.s.ai, "mode", "Mode de fonctionnement", [("ollama", "Ollama (local)"), ("api", "API (en ligne)")])
        self._spin(lay, self.s.ai, "request_timeout_s", "Délai maximal d'une réponse du modèle", 10, 900, " s")
        lay.addWidget(muted("Le choix du modèle se fait dans « Modèles IA ». Skydock exige un modèle vision vérifié ou déclaré."))

    def _local(self, lay):
        lay.addWidget(OllamaPanel(self.orch))

    def _api(self, lay):
        lay.addWidget(ApiPanel(self.orch))

    def _island(self, lay):
        c = self.s.island
        self._check(lay, c, "always_visible", "Toujours visible (sinon : uniquement pendant les activités)", island=True)
        self._check(lay, c, "notch_mode", "Mode encoche (collée au bord supérieur)", island=True)
        self._check(lay, c, "expand_on_click", "Développer au clic", island=True)
        self._check(lay, c, "expand_on_hover", "Développer au survol de la souris", island=True)
        self._check(lay, c, "collapse_on_leave", "Se replier quand le curseur s'éloigne", island=True)
        self._check(lay, c, "auto_expand_on_task", "Développer automatiquement pendant les tâches", island=True)
        self._check(lay, c, "auto_collapse", "Revenir automatiquement à l'état compact", island=True)
        self._spin(lay, c, "auto_collapse_seconds", "Délai avant retour compact", 2, 120, " s", island=True)
        self._spin(lay, c, "notification_duration_ms", "Durée d'affichage des notifications", 1, 30, " s", island=True, scale=1000)
        self._check(lay, c, "draggable", "Déplaçable à la souris", island=True)
        b = button("Personnaliser l'apparence (aperçu en direct)…", primary=True); b.clicked.connect(self._open_island); lay.addWidget(b)

    def _custom(self, lay):
        lay.addWidget(muted("Configurations prédéfinies :"))
        row = hbox(stretch_end=True)
        for key in PRESETS:
            b = button(PRESET_LABELS[key]); b.clicked.connect(lambda _c=False, k=key: self._preset(k)); row.addWidget(b)
        lay.addLayout(row)
        r = button("Revenir aux paramètres par défaut", danger=True); r.clicked.connect(self._reset_island); lay.addWidget(r)
        self._check(lay, self.s.island, "animations_enabled", "Animations activées", island=True)
        self._check(lay, self.s.island, "show_model", "Afficher le modèle utilisé", island=True)
        self._check(lay, self.s.island, "show_progress", "Afficher la progression", island=True)
        self._check(lay, self.s.island, "show_preview", "Afficher l'aperçu de l'activité", island=True)

    def _preset(self, key: str) -> None:
        self.ctl.apply_island_config(apply_preset(self.s.island, key))

    def _reset_island(self) -> None:
        d = IslandConfig(); d.monitor_index = self.s.island.monitor_index; self.ctl.apply_island_config(d)

    def _voice(self, lay):
        v = self.s.voice
        self._check(lay, v, "enabled", "Activer la commande vocale")
        self._combo(lay, v, "whisper_model", "Modèle de reconnaissance", [("tiny", "tiny — rapide, moins précis"), ("base", "base — équilibré"), ("small", "small — précis, plus lourd")])
        self._combo(lay, v, "language", "Langue parlée", [("fr", "Français"), ("en", "English"), ("es", "Español"), ("de", "Deutsch")])
        self._spin(lay, v, "silence_ms", "Silence de fin de phrase", 300, 5000, " ms")
        self._spin(lay, v, "max_record_s", "Durée maximale d'enregistrement", 3, 120, " s")
        self._check(lay, v, "tts_enabled", "Réponse vocale (synthèse Windows, hors ligne)")
        self._check(lay, v, "confirm_transcript", "Relire le texte dicté avant de l'envoyer (Entrée pour valider)")
        devices = [("", "Micro par défaut de Windows")] + [(n, n) for n in mic.list_input_devices()]
        self._combo(lay, v, "input_device", "Microphone", devices)
        ok, why = self.orch.voice.availability()
        pill = StatusPill("Disponible" if ok else "Indisponible", "ok" if ok else "warn")
        lay.addLayout(hbox(pill, muted(why if not ok else "Micro et reconnaissance locale prêts.")))
        lay.addWidget(muted("Le micro n'est actif que pendant l'écoute : l'Island passe en « Écoute » et un clic sur le micro l'interrompt. "
                            "Au premier usage, le modèle de reconnaissance est téléchargé une fois (Internet requis), puis tout fonctionne hors ligne."))

    def _vision(self, lay):
        self._combo(lay, self.s.vision, "observation_mode", "Observation de l'écran", OBS_MODES)
        self._spin(lay, self.s.vision, "monitor_index", "Écran capturé (1 = principal, 0 = tous)", 0, 16)
        self._spin(lay, self.s.vision, "max_dimension", "Taille maximale de l'image envoyée", 512, 3840, " px")
        self._spin(lay, self.s.vision, "continuous_interval_s", "Intervalle (mode continu)", 2, 300, " s")
        self._check(lay, self.s.vision, "keep_captures", "Conserver les captures de l'agent sur ce PC",
                    hint="Désactivé par défaut : les captures ne restent qu'en mémoire pendant la session.")
        lay.addWidget(muted("Skydock n'observe jamais l'écran sans indicateur : point bleu sur l'Island et mention « Skydock observe votre écran »."))

    def _cu(self, lay):
        c = self.s.computer_use
        self._spin(lay, c, "max_steps", "Nombre maximal d'étapes par tâche", 1, 200)
        self._spin(lay, c, "step_delay_ms", "Pause après chaque action", 100, 10000, " ms")
        self._check(lay, c, "confirm_sensitive", "Demander confirmation avant les actions sensibles")
        self._check(lay, c, "confirm_all", "Demander confirmation avant CHAQUE action")
        self._check(lay, c, "detect_manual_takeover", "Mettre en pause si je bouge la souris moi-même")
        self._check(lay, c, "panic_hotkey_enabled", "Arrêt d'urgence : Ctrl + Alt + X")
        lay.addWidget(muted("Limite Windows : Skydock ne peut pas piloter une application lancée « en tant qu'administrateur » "
                            "si Skydock ne l'est pas lui-même."))

    def _privacy(self, lay):
        self._check(lay, self.s.privacy, "api_screenshot_consent", "J'autorise l'envoi de captures d'écran à un fournisseur API",
                    hint="Sans cet accord, le mode API refuse de démarrer une tâche. Le mode Ollama n'envoie rien hors de ce PC.")
        self._spin(lay, self.s.privacy, "history_retention_days", "Supprimer automatiquement l'historique après (0 = jamais)", 0, 3650, " j")
        b = button("Supprimer tout l'historique maintenant", danger=True); b.clicked.connect(self._clear); lay.addWidget(b)
        lay.addWidget(muted("Les clés API sont chiffrées avec votre compte Windows (DPAPI) et ne sont jamais écrites dans les journaux."))

    def _clear(self) -> None:
        if QMessageBox.question(self, APP_NAME, "Supprimer définitivement conversations, tâches terminées et captures ?") == QMessageBox.StandardButton.Yes:
            self.orch.clear_history()

    def _notif(self, lay):
        n = self.s.notifications
        for attr, text in (("task_started", "Tâche commencée"), ("task_finished", "Tâche terminée"), ("task_paused", "Tâche en pause"),
                           ("error", "Erreur"), ("confirmation", "Demande de confirmation"), ("model_unavailable", "Modèle indisponible / agent déconnecté")):
            self._check(lay, n, attr, text)

    def _startup(self, lay):
        cb = self._check(lay, self.s, "launch_on_startup", "Lancer Skydock au démarrage de Windows (en arrière-plan)")
        real = autostart.is_enabled()
        lay.addWidget(muted("Entrée de registre actuelle : " + ("présente" if real else "absente") +
                            ("" if sys.platform.startswith("win") else " (Windows uniquement)")))

    def _storage(self, lay):
        d = paths.data_dir()
        lines = [f"Dossier : {d}", f"Base des tâches : {fmt(paths.database_file().stat().st_size) if paths.database_file().exists() else '0 Ko'}",
                 f"Captures conservées : {fmt(dir_size(d / 'captures'))}", f"Journaux : {fmt(dir_size(d / 'logs'))}"]
        lay.addWidget(muted("\n".join(lines)))
        b = button("Ouvrir le dossier"); b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))); lay.addWidget(b)
        b2 = button("Supprimer l'historique", danger=True); b2.clicked.connect(self._clear); lay.addWidget(b2)

    def _about(self, lay):
        lay.addWidget(muted(f"{APP_NAME} {__version__}\nPython {platform.python_version()} · Qt {QT_VERSION_STR} · PyQt {PYQT_VERSION_STR}\n{platform.platform()}"))
        try:
            import mss  # noqa: F401
            cap = "disponible"
        except Exception:  # noqa: BLE001
            cap = "ABSENT"
        lay.addWidget(muted(f"Capture d'écran (mss) : {cap}\nMicro (sounddevice) : {'disponible' if mic.sounddevice_available() else 'absent'}\n"
                            f"Reconnaissance vocale (faster-whisper) : {'disponible' if faster_whisper_available() else 'absent'}\n"
                            f"PowerShell (réponse vocale) : {'disponible' if shutil.which('powershell') else 'absent'}"))
        lay.addWidget(muted("Prérequis : Windows 11, Ollama (mode local) avec un modèle vision, ou une clé API. Les modèles ne sont pas inclus. "
                            "Voir README.md et NOTICE.md pour les licences."))
