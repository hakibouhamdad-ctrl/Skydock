"""Sélection du fournisseur/modèle, état de connexion, capacités vision. Appels réseau hors thread GUI."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from PyQt6.QtCore import QObject, pyqtSignal

from ..config import Settings
from ..core.async_utils import run_async
from ..security.api_key_storage import ApiKeyStorage
from .api_provider import PRESETS, ApiProvider
from .base import ModelInfo, Provider, ProviderError
from .ollama_provider import OllamaProvider
from .vision_capabilities import VisionState, verify_key, verify_vision, vision_state

log = logging.getLogger(__name__)


@dataclass
class ModelStatus:
    connected: bool | None = None          # None = pas encore testé
    message: str = "Non testé"
    models: list[ModelInfo] = field(default_factory=list)
    busy: bool = False
    version: str = ""


class ModelManager(QObject):
    changed = pyqtSignal()
    vision_checked = pyqtSignal(str, bool, str)       # modèle, ok, message

    def __init__(self, settings: Settings, keys: ApiKeyStorage | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.keys = keys or ApiKeyStorage()
        self.status = ModelStatus()

    # ------------------------------------------------------------------ sélection
    @property
    def mode(self) -> str:
        return self.settings.ai.mode

    @property
    def model_name(self) -> str:
        a = self.settings.ai
        return a.ollama_model if a.mode == "ollama" else a.api_model

    @property
    def provider_key(self) -> str:
        return "ollama" if self.mode == "ollama" else self.settings.ai.api_provider

    def provider(self) -> Provider:
        a = self.settings.ai
        if a.mode == "ollama":
            return OllamaProvider(a.ollama_url)
        return ApiProvider(a.api_provider, a.api_base_url, lambda p=a.api_provider: self.keys.get_key(p))

    def display_label(self) -> str:
        if not self.model_name:
            return ""
        where = "Ollama" if self.mode == "ollama" else PRESETS.get(self.settings.ai.api_provider, ("API",))[0]
        return f"{self.model_name} ({where})"

    def select_model(self, name: str) -> None:
        if self.mode == "ollama":
            self.settings.ai.ollama_model = name
        else:
            self.settings.ai.api_model = name
        self.changed.emit()

    def set_mode(self, mode: str) -> None:
        if mode in ("ollama", "api") and mode != self.settings.ai.mode:
            self.settings.ai.mode = mode
            self.status = ModelStatus()
            self.changed.emit()

    def connected_ok(self) -> bool:
        return self.status.connected is True

    # ------------------------------------------------------------------ vision
    def info_for(self, name: str) -> ModelInfo | None:
        return next((m for m in self.status.models if m.name == name), None)

    def vision_state(self, name: str | None = None) -> VisionState:
        name = name or self.model_name
        if not name:
            return VisionState.UNKNOWN
        key = verify_key(self.mode, self.provider_key, name)
        return vision_state(self.info_for(name), self.settings.ai.vision_verified, key)

    # ------------------------------------------------------------------ opérations asynchrones
    def refresh(self) -> None:
        """Teste la connexion puis récupère la liste des modèles."""
        if self.status.busy:
            return
        self.status.busy = True; self.status.message = "Connexion en cours…"; self.changed.emit()
        provider = self.provider()

        def work():
            st = provider.check()
            models = provider.list_models() if st.ok else []
            return st, models

        def done(res, err):
            self.status.busy = False
            if err is not None:
                msg = {"auth": "Clé API refusée ou absente.", "offline": "Connexion impossible."}.get(
                    getattr(err, "kind", ""), str(err))
                self.status.connected, self.status.message, self.status.models = False, msg, []
            else:
                st, models = res
                self.status.connected, self.status.message, self.status.version = st.ok, st.message, st.version
                self.status.models = models
                if st.ok and not models:
                    self.status.message += " Aucun modèle installé." if self.mode == "ollama" else " Aucun modèle listé."
            self.changed.emit()

        run_async(work, done)

    def verify_vision_async(self, name: str | None = None) -> None:
        name = name or self.model_name
        if not name:
            self.vision_checked.emit("", False, "Aucun modèle sélectionné.")
            return
        provider, key = self.provider(), verify_key(self.mode, self.provider_key, name)
        timeout = float(self.settings.ai.request_timeout_s)
        self.status.busy = True; self.status.message = f"Test de vision de « {name} »…"; self.changed.emit()

        def done(res, err):
            self.status.busy = False
            ok, msg = (False, str(err)) if err is not None else res
            if err is None:
                self.settings.ai.vision_verified[key] = bool(ok)     # une erreur technique n'est pas un verdict de vision
            else:
                log.warning("test de vision impossible : %s", err)
                msg = f"Test impossible (ce n'est pas un verdict sur le modèle) : {err}"
            self.status.message = msg
            self.changed.emit()
            self.vision_checked.emit(name, bool(ok), msg)

        run_async(lambda: verify_vision(provider, name, timeout), done)

    # ------------------------------------------------------------------ prêt à piloter ?
    def readiness(self) -> tuple[bool, str]:
        """(prêt, raison). « Prêt » exige modèle choisi, connexion confirmée et vision exploitable."""
        if not self.model_name:
            return False, "Aucun modèle IA sélectionné."
        if self.mode == "api" and not self.keys.has_key(self.settings.ai.api_provider):
            return False, "Aucune clé API enregistrée pour ce fournisseur."
        if self.status.connected is False:
            return False, self.status.message or "Fournisseur injoignable."
        vs = self.vision_state()
        if not vs.usable:
            return False, f"Le modèle « {self.model_name} » : {vs.label.lower()}. Choisissez un modèle vision ou lancez le test de vision."
        if self.mode == "api" and not self.settings.privacy.api_screenshot_consent:
            return False, "Autorisez d'abord l'envoi de captures d'écran à ce fournisseur (Paramètres › Confidentialité)."
        return True, "Prêt"
