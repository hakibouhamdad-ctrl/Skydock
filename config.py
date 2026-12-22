"""Configuration persistante (JSON, écriture atomique) — sans dépendance Qt."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from . import paths

log = logging.getLogger(__name__)

STATES = ["idle", "listening", "thinking", "working", "paused", "success", "error"]

# Animations disponibles par état (choix proposés dans la personnalisation).
STATE_ANIMATIONS: dict[str, list[str]] = {
    "idle": ["none", "breathe"],
    "listening": ["pulse", "bars", "none"],
    "thinking": ["dots", "orbit", "none"],
    "working": ["spinner", "sweep", "none"],
    "paused": ["blink", "none"],
    "success": ["check", "none"],
    "error": ["shake", "none"],
}

DEFAULT_STATE_STYLES: dict[str, dict[str, Any]] = {
    "idle": {"animation": "none", "show_text": False},
    "listening": {"animation": "pulse", "show_text": True},
    "thinking": {"animation": "dots", "show_text": True},
    "working": {"animation": "spinner", "show_text": True},
    "paused": {"animation": "blink", "show_text": True},
    "success": {"animation": "check", "show_text": True},
    "error": {"animation": "shake", "show_text": True},
}

LAYOUTS = ["icon_left", "icon_right", "centered"]


def _default_state_styles() -> dict[str, dict[str, Any]]:
    return {k: dict(v) for k, v in DEFAULT_STATE_STYLES.items()}


@dataclass
class IslandConfig:
    # --- Apparence ---
    compact_width: int = 190
    compact_height: int = 38
    expanded_width: int = 520
    expanded_height: int = 210
    corner_radius: int = 100          # 0-100 % du rayon maximal (pilule complète = 100)
    anchor: str = "top_center"         # top_center | custom
    offset_x: int = 0                  # décalage horizontal (px logiques)
    offset_y: int = 8                  # décalage vertical depuis le haut
    monitor_index: int = 0
    icon_size: int = 18
    font_size: int = 10
    secondary_opacity: int = 70        # % — texte/éléments secondaires uniquement (le fond reste #000)
    animations_enabled: bool = True
    # --- Comportement ---
    always_visible: bool = True        # False : visible uniquement pendant les activités
    expand_on_click: bool = True
    auto_expand_on_task: bool = False
    auto_collapse: bool = True
    auto_collapse_seconds: int = 8
    notification_duration_ms: int = 3500
    draggable: bool = True
    notch_mode: bool = False           # encoche : collée au bord supérieur, coins du haut évasés
    collapse_on_leave: bool = True     # se replie dès que le curseur s'éloigne
    expand_on_hover: bool = True       # se développe au survol de la souris
    layout: str = "icon_left"
    show_model: bool = True
    show_progress: bool = True
    show_preview: bool = True
    show_quick_settings: bool = True
    # --- États ---
    state_styles: dict[str, dict[str, Any]] = field(default_factory=_default_state_styles)
    preset: str = "classic"

    def validate(self) -> "IslandConfig":
        """Ramène toutes les valeurs dans des bornes sûres (jamais d'exception)."""
        def clamp(v: Any, lo: int, hi: int, default: int) -> int:
            try:
                return max(lo, min(hi, int(v)))
            except (TypeError, ValueError):
                return default

        self.compact_width = clamp(self.compact_width, 100, 600, 190)
        self.compact_height = clamp(self.compact_height, 26, 90, 38)
        self.expanded_width = clamp(self.expanded_width, 360, 900, 520)
        self.expanded_height = clamp(self.expanded_height, 150, 500, 210)
        self.expanded_width = max(self.expanded_width, self.compact_width + 40)
        self.expanded_height = max(self.expanded_height, self.compact_height + 60)
        self.corner_radius = clamp(self.corner_radius, 0, 100, 100)
        self.offset_x = clamp(self.offset_x, -5000, 5000, 0)
        self.offset_y = clamp(self.offset_y, 0, 3000, 8)
        self.monitor_index = clamp(self.monitor_index, 0, 16, 0)
        self.icon_size = clamp(self.icon_size, 10, 40, 18)
        self.font_size = clamp(self.font_size, 7, 20, 10)
        self.secondary_opacity = clamp(self.secondary_opacity, 20, 100, 70)
        self.auto_collapse_seconds = clamp(self.auto_collapse_seconds, 2, 120, 8)
        self.notification_duration_ms = clamp(self.notification_duration_ms, 1000, 30000, 3500)
        self.notch_mode = bool(self.notch_mode)
        self.collapse_on_leave = bool(self.collapse_on_leave)
        self.expand_on_hover = bool(self.expand_on_hover)
        if self.layout not in LAYOUTS:
            self.layout = "icon_left"
        if self.anchor not in ("top_center", "custom"):
            self.anchor = "top_center"
        styles = _default_state_styles()
        raw = self.state_styles if isinstance(self.state_styles, dict) else {}
        for state in STATES:
            cur = raw.get(state)
            if isinstance(cur, dict):
                anim = cur.get("animation")
                if anim in STATE_ANIMATIONS[state]:
                    styles[state]["animation"] = anim
                if isinstance(cur.get("show_text"), bool):
                    styles[state]["show_text"] = cur["show_text"]
        self.state_styles = styles
        return self

    def copy(self) -> "IslandConfig":
        c = replace(self)
        c.state_styles = {k: dict(v) for k, v in self.state_styles.items()}
        return c

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IslandConfig":
        known = {f.name for f in fields(cls)}
        cfg = cls(**{k: v for k, v in (data or {}).items() if k in known})
        return cfg.validate()


# ---------------------------------------------------------------- Presets
def _preset(**kw: Any) -> dict[str, Any]:
    return kw


PRESETS: dict[str, dict[str, Any]] = {
    "minimal": _preset(
        compact_width=130, compact_height=32, expanded_width=440, expanded_height=180,
        icon_size=14, font_size=9, always_visible=False, auto_expand_on_task=False,
        show_model=False, show_progress=False, show_preview=False, layout="centered",
    ),
    "classic": _preset(
        compact_width=190, compact_height=38, expanded_width=520, expanded_height=210,
        icon_size=18, font_size=10, always_visible=True, auto_expand_on_task=False,
        show_model=True, show_progress=True, show_preview=True, layout="icon_left",
    ),
    "productivity": _preset(
        compact_width=260, compact_height=40, expanded_width=600, expanded_height=250,
        icon_size=18, font_size=10, always_visible=True, auto_expand_on_task=True,
        auto_collapse_seconds=12, show_model=True, show_progress=True, show_preview=True,
        layout="icon_left",
    ),
    "expanded": _preset(
        compact_width=320, compact_height=44, expanded_width=700, expanded_height=300,
        icon_size=22, font_size=11, always_visible=True, auto_expand_on_task=True,
        auto_collapse=False, show_model=True, show_progress=True, show_preview=True,
        layout="icon_left",
    ),
}
PRESET_LABELS = {"minimal": "Minimal", "classic": "Classic",
                 "productivity": "Productivity", "expanded": "Expanded"}


def apply_preset(cfg: IslandConfig, name: str) -> IslandConfig:
    """Retourne une copie de `cfg` avec le preset appliqué (position conservée)."""
    if name not in PRESETS:
        raise KeyError(name)
    out = cfg.copy()
    for k, v in PRESETS[name].items():
        setattr(out, k, v)
    out.state_styles = _default_state_styles()
    out.preset = name
    return out.validate()


# ---------------------------------------------------------------- Sections de paramètres
@dataclass
class AIConfig:
    mode: str = "ollama"                    # ollama | api
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = ""
    api_provider: str = "openai"            # openai | anthropic | openrouter | gemini | custom
    api_base_url: str = ""                  # utilisé si provider == custom (ou pour surcharger)
    api_model: str = ""
    request_timeout_s: int = 120
    vision_verified: dict = field(default_factory=dict)   # "mode:provider:modèle" -> bool (test réel)


@dataclass
class VisionConfig:
    observation_mode: str = "task"          # demand | task | continuous
    max_dimension: int = 1280               # côté le plus long envoyé au modèle
    monitor_index: int = 1                  # 1 = écran principal (mss), 0 = tous les écrans
    continuous_interval_s: int = 5
    keep_captures: bool = False             # conserver les captures sur disque


@dataclass
class ComputerUseConfig:
    max_steps: int = 25
    step_delay_ms: int = 700
    confirm_sensitive: bool = True
    confirm_all: bool = False
    detect_manual_takeover: bool = True
    panic_hotkey_enabled: bool = True       # Ctrl+Alt+X arrête l'agent


@dataclass
class VoiceConfig:
    enabled: bool = True
    whisper_model: str = "base"             # tiny | base | small
    language: str = "fr"
    tts_enabled: bool = False
    confirm_transcript: bool = True         # relire le texte dicté avant de l'envoyer
    silence_ms: int = 1200
    max_record_s: int = 30
    input_device: str = ""                  # vide = périphérique par défaut


@dataclass
class PrivacyConfig:
    api_screenshot_consent: bool = False    # accord explicite d'envoyer des captures à un fournisseur API
    history_retention_days: int = 0         # 0 = illimité


@dataclass
class NotificationConfig:
    task_started: bool = True
    task_finished: bool = True
    task_paused: bool = True
    error: bool = True
    confirmation: bool = True
    model_unavailable: bool = True


@dataclass
class GeneralConfig:
    minimize_to_tray_on_close: bool = True


def _load_section(cls, data):
    """Charge un dataclass plat en ignorant toute valeur de mauvais type."""
    obj = cls()
    if not isinstance(data, dict):
        return obj
    for f in fields(cls):
        if f.name not in data:
            continue
        cur, val = getattr(obj, f.name), data[f.name]
        if isinstance(cur, bool):
            ok = isinstance(val, bool)
        elif isinstance(cur, int):
            ok = isinstance(val, int) and not isinstance(val, bool)
        elif isinstance(cur, str):
            ok = isinstance(val, str)
        elif isinstance(cur, dict):
            ok = isinstance(val, dict) and all(isinstance(k, str) and isinstance(v, bool) for k, v in val.items())
        else:
            ok = False
        if ok:
            setattr(obj, f.name, val)
    return obj


def _clamp_sections(s: "Settings") -> None:
    ai, v, cu, vo, pr = s.ai, s.vision, s.computer_use, s.voice, s.privacy
    if ai.mode not in ("ollama", "api"):
        ai.mode = "ollama"
    ai.request_timeout_s = max(10, min(900, ai.request_timeout_s))
    if v.observation_mode not in ("demand", "task", "continuous"):
        v.observation_mode = "task"
    v.max_dimension = max(512, min(3840, v.max_dimension))
    v.monitor_index = max(0, min(16, v.monitor_index))
    v.continuous_interval_s = max(2, min(300, v.continuous_interval_s))
    cu.max_steps = max(1, min(200, cu.max_steps))
    cu.step_delay_ms = max(100, min(10000, cu.step_delay_ms))
    if vo.whisper_model not in ("tiny", "base", "small", "medium"):
        vo.whisper_model = "base"
    vo.silence_ms = max(300, min(5000, vo.silence_ms))
    vo.max_record_s = max(3, min(120, vo.max_record_s))
    pr.history_retention_days = max(0, min(3650, pr.history_retention_days))


@dataclass
class Settings:
    island: IslandConfig = field(default_factory=IslandConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    computer_use: ComputerUseConfig = field(default_factory=ComputerUseConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    privacy: PrivacyConfig = field(default_factory=PrivacyConfig)
    notifications: NotificationConfig = field(default_factory=NotificationConfig)
    general: GeneralConfig = field(default_factory=GeneralConfig)
    launch_on_startup: bool = False
    language: str = "fr"
    first_run_done: bool = False
    schema_version: int = 2

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or paths.settings_file()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls()
        except (OSError, json.JSONDecodeError):
            log.warning("settings illisibles — valeurs par défaut utilisées")
            try:
                Path(path).replace(Path(path).with_suffix(".corrupt.json"))
            except OSError:
                pass
            return cls()
        if not isinstance(data, dict):
            return cls()
        s = cls()
        s.island = IslandConfig.from_dict(data.get("island", {}))
        s.ai = _load_section(AIConfig, data.get("ai"))
        s.vision = _load_section(VisionConfig, data.get("vision"))
        s.computer_use = _load_section(ComputerUseConfig, data.get("computer_use"))
        s.voice = _load_section(VoiceConfig, data.get("voice"))
        s.privacy = _load_section(PrivacyConfig, data.get("privacy"))
        s.notifications = _load_section(NotificationConfig, data.get("notifications"))
        s.general = _load_section(GeneralConfig, data.get("general"))
        for name in ("launch_on_startup", "first_run_done"):
            if isinstance(data.get(name), bool):
                setattr(s, name, data[name])
        if isinstance(data.get("language"), str):
            s.language = data["language"]
        _clamp_sections(s)
        return s

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def save(self, path: Path | None = None) -> Path:
        path = Path(path or paths.settings_file())
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
        return path
