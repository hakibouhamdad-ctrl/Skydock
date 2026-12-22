"""Ollama local : détection, modèles installés, capacités réelles (vision), chat."""
from __future__ import annotations

import logging

from .base import ModelInfo, Msg, Provider, ProviderError, ProviderStatus, b64, http_json

log = logging.getLogger(__name__)
DEFAULT_URL = "http://127.0.0.1:11434"


def _vision_from_show(show: dict) -> tuple[bool | None, str]:
    """Déduit la capacité vision d'une réponse /api/show. Source de vérité : le champ `capabilities`."""
    caps = show.get("capabilities")
    if isinstance(caps, list):
        return ("vision" in caps), "metadata"
    # Anciennes versions d'Ollama : pas de `capabilities` → indices structurels
    if show.get("projector_info"):
        return True, "heuristic"
    info = show.get("model_info") or {}
    if any(".vision." in k or k.endswith(".vision") for k in info):
        return True, "heuristic"
    fam = (show.get("details") or {}).get("families") or []
    if "clip" in fam or "mllama" in fam:
        return True, "heuristic"
    return None, ""           # indéterminé : on ne le présente PAS comme texte seul ni comme vision


class OllamaProvider(Provider):
    key = "ollama"
    label = "Ollama (local)"
    is_local = True

    def __init__(self, base_url: str = DEFAULT_URL) -> None:
        self.base = (base_url or DEFAULT_URL).rstrip("/")
        self._show_cache: dict[str, dict] = {}

    def check(self) -> ProviderStatus:
        try:
            v = http_json(f"{self.base}/api/version", timeout=3)
        except ProviderError as e:
            if e.kind == "offline":
                return ProviderStatus(False, "Ollama est injoignable. Lancez Ollama (ollama serve) puis réessayez.")
            return ProviderStatus(False, str(e))
        return ProviderStatus(True, "Ollama est connecté.", str(v.get("version", "")))

    def loaded_models(self) -> set[str]:
        try:
            ps = http_json(f"{self.base}/api/ps", timeout=3)
        except ProviderError:
            return set()
        return {m.get("name", "") for m in ps.get("models", [])} | {m.get("model", "") for m in ps.get("models", [])}

    def describe(self, name: str) -> tuple[bool | None, str]:
        return _vision_from_show(self._model_show(name))

    def _model_show(self, name: str) -> dict:
        if name not in self._show_cache:
            try:
                self._show_cache[name] = http_json(
                    f"{self.base}/api/show", method="POST", body={"model": name}, timeout=15)
            except ProviderError:
                self._show_cache[name] = {}
        return self._show_cache[name]

    def list_models(self) -> list[ModelInfo]:
        tags = http_json(f"{self.base}/api/tags", timeout=6)
        loaded = self.loaded_models()
        out: list[ModelInfo] = []
        for m in tags.get("models", []):
            name = m.get("name") or m.get("model") or ""
            if not name:
                continue
            vision, src = self.describe(name)
            d = m.get("details") or {}
            out.append(ModelInfo(name=name, size_bytes=int(m.get("size") or 0), vision=vision, vision_source=src,
                                 loaded=name in loaded,
                                 details=" · ".join(x for x in (d.get("parameter_size"), d.get("quantization_level")) if x)))
        return out

    def chat(self, model: str, messages: list[Msg], *, json_mode: bool = False,
             timeout: float = 120.0, max_tokens: int = 1024) -> str:
        body = {"model": model, "stream": False, "keep_alive": "10m",
                "messages": [{"role": m.role, "content": m.text, **({"images": [b64(i) for i in m.images]} if m.images else {})}
                             for m in messages],
                "options": {"temperature": 0.1, "num_predict": max_tokens}}
        thinking = "thinking" in (self._model_show(model).get("capabilities") or [])
        if thinking:
            body["think"] = False
            body["options"]["num_ctx"] = 8192
        if json_mode and not thinking:
            body["format"] = "json"
        try:
            resp = http_json(f"{self.base}/api/chat", method="POST", body=body, timeout=timeout)
        except ProviderError as e:
            if e.kind == "model":
                raise ProviderError("model", f"Le modèle « {model} » n'est pas installé dans Ollama.") from None
            raise
        message = resp.get("message") or {}
        text = message.get("content") or (message.get("thinking") if thinking else None)
        if not isinstance(text, str):
            raise ProviderError("parse", "Réponse d'Ollama sans contenu.")
        return text
