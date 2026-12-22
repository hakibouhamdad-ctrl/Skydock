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
        self._caps: dict[str, list[str]] = {}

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
        try:
            show = http_json(f"{self.base}/api/show", method="POST", body={"model": name}, timeout=15)
        except ProviderError:
            return None, ""
        return _vision_from_show(show)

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

    def _capabilities(self, model: str) -> list[str]:
        if model not in self._caps:
            try:
                show = http_json(f"{self.base}/api/show", method="POST", body={"model": model}, timeout=15)
                self._caps[model] = list(show.get("capabilities") or [])
            except ProviderError:
                return []
        return self._caps[model]

    def chat(self, model: str, messages: list[Msg], *, json_mode: bool = False,
             timeout: float = 120.0, max_tokens: int = 1024) -> str:
        thinking = "thinking" in self._capabilities(model)
        body = {"model": model, "stream": False, "keep_alive": "10m",
                "messages": [{"role": m.role, "content": m.text, **({"images": [b64(i) for i in m.images]} if m.images else {})}
                             for m in messages],
                # num_ctx : le défaut d'Ollama est trop petit pour une capture + l'historique
                "options": {"temperature": 0.1, "num_predict": max(max_tokens, 1024), "num_ctx": 8192}}
        if thinking:
            # Qwen 3.x : avec la réflexion activée et des images, la réponse part dans `thinking` et `content` reste vide.
            # Et `format=json` est mal géré quand la réflexion est coupée : on s'en passe (le JSON est extrait du texte).
            body["think"] = False
        elif json_mode:
            body["format"] = "json"
        timeout = max(timeout, 300.0)           # un modèle local sur un PC modeste est lent, surtout au 1er chargement
        try:
            resp = self._post_chat(body, timeout)
        except ProviderError as e:
            if e.kind == "model":
                raise ProviderError("model", f"Le modèle « {model} » n'est pas installé dans Ollama.") from None
            if thinking and e.kind == "http" and "think" in str(e).lower():
                body.pop("think", None)
                resp = self._post_chat(body, timeout)
            else:
                raise
        msg = resp.get("message") or {}
        text = msg.get("content") or msg.get("thinking") or ""
        if not str(text).strip():
            raise ProviderError("parse", f"Ollama a renvoyé une réponse vide (fin : {resp.get('done_reason', 'inconnue')}).")
        return str(text)

    def _post_chat(self, body: dict, timeout: float) -> dict:
        return http_json(f"{self.base}/api/chat", method="POST", body=body, timeout=timeout)
