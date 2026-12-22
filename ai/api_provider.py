"""Fournisseurs API : format OpenAI-compatible (OpenAI, OpenRouter, Gemini, personnalisé) et Anthropic."""
from __future__ import annotations

import logging
import time
from typing import Callable

from .base import ModelInfo, Msg, Provider, ProviderError, ProviderStatus, b64, http_json

log = logging.getLogger(__name__)

# clé -> (libellé, URL de base, format)
PRESETS: dict[str, tuple[str, str, str]] = {
    "openai": ("OpenAI", "https://api.openai.com/v1", "openai"),
    "anthropic": ("Anthropic (Claude)", "https://api.anthropic.com", "anthropic"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "openai"),
    "gemini": ("Google Gemini (compatible OpenAI)", "https://generativelanguage.googleapis.com/v1beta/openai", "openai"),
    "custom": ("Personnalisé (compatible OpenAI)", "", "openai"),
}


class ApiProvider(Provider):
    is_local = False
    retry_delays: tuple[float, ...] = (2.0, 5.0, 10.0)

    def __init__(self, preset: str, base_url: str, key_getter: Callable[[], str | None]) -> None:
        label, default_base, fmt = PRESETS.get(preset, PRESETS["custom"])
        self.key, self.label, self.fmt = preset, label, fmt
        self.base = (base_url or default_base).rstrip("/")
        self._key_getter = key_getter

    # -- en-têtes (la clé n'existe qu'en mémoire, jamais journalisée)
    def _headers(self) -> dict[str, str]:
        key = self._key_getter()
        if not key:
            raise ProviderError("auth", "Aucune clé API enregistrée pour ce fournisseur.")
        if self.fmt == "anthropic":
            return {"x-api-key": key, "anthropic-version": "2023-06-01"}
        return {"Authorization": f"Bearer {key}"}

    def check(self) -> ProviderStatus:
        if not self.base:
            return ProviderStatus(False, "URL du fournisseur manquante.")
        try:
            models = self.list_models()
        except ProviderError as e:
            msg = {"auth": "Clé API refusée ou absente.", "offline": "Connexion impossible (réseau ?)."}.get(e.kind, str(e))
            return ProviderStatus(False, msg)
        return ProviderStatus(True, f"Connecté — {len(models)} modèle(s) disponible(s).")

    def list_models(self) -> list[ModelInfo]:
        if self.fmt == "anthropic":
            data = http_json(f"{self.base}/v1/models?limit=100", headers=self._headers(), timeout=15)
            return [ModelInfo(name=m["id"], details=m.get("display_name", "")) for m in data.get("data", []) if "id" in m]
        data = http_json(f"{self.base}/models", headers=self._headers(), timeout=15)
        names = sorted({m.get("id", "") for m in data.get("data", []) if m.get("id")})
        return [ModelInfo(name=n) for n in names]     # vision : inconnue tant qu'elle n'est pas vérifiée

    def chat(self, model: str, messages: list[Msg], *, json_mode: bool = False,
             timeout: float = 120.0, max_tokens: int = 1024) -> str:
        if not model:
            raise ProviderError("config", "Aucun modèle sélectionné.")
        if self.fmt == "anthropic":
            return self._chat_anthropic(model, messages, timeout, max_tokens)
        return self._chat_openai(model, messages, json_mode, timeout, max_tokens)

    def _chat_openai(self, model, messages, json_mode, timeout, max_tokens) -> str:
        msgs = []
        for m in messages:
            if m.images:
                parts = [{"type": "text", "text": m.text}] + [
                    {"type": "image_url", "image_url": {"url": f"data:{_mime(i)};base64,{b64(i)}"}} for i in m.images]
                msgs.append({"role": m.role, "content": parts})
            else:
                msgs.append({"role": m.role, "content": m.text})
        # Les modèles « à réflexion » comptent leur réflexion dans la limite de jetons : un petit budget donne une réponse vide.
        limit = max(max_tokens, 4096)
        body = {"model": model, "messages": msgs, "temperature": 0.1}
        body["max_completion_tokens" if self.key == "openai" else "max_tokens"] = limit
        if self.key == "gemini":
            body["reasoning_effort"] = "low"
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        url = f"{self.base}/chat/completions"
        try:
            resp = self._post(url, body, timeout)
        except ProviderError as e:
            if not str(e).startswith("HTTP 400"):
                raise
            for optional in ("response_format", "reasoning_effort", "temperature"):   # refusés par certains modèles
                body.pop(optional, None)
            resp = self._post(url, body, timeout)
        try:
            content = resp["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("parse", "Réponse du fournisseur sans contenu exploitable.") from None
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        if not str(content or "").strip():
            reason = resp["choices"][0].get("finish_reason", "inconnue")
            raise ProviderError("parse", f"Le modèle a renvoyé une réponse vide (fin : {reason}).")
        return str(content)

    def _post(self, url: str, body: dict, timeout: float) -> dict:
        """POST avec nouvelles tentatives sur les surcharges passagères (429, 500, 503, 529)."""
        for delay in (*self.retry_delays, None):
            try:
                return http_json(url, method="POST", headers=self._headers(), body=body, timeout=timeout)
            except ProviderError as e:
                code = str(e)[:8]
                if code not in ("HTTP 429", "HTTP 500", "HTTP 503", "HTTP 529"):
                    raise
                if delay is None:
                    why = ("quota ou limite de débit atteinte (429)" if code == "HTTP 429"
                           else f"service du fournisseur surchargé ({code[5:]})")
                    raise ProviderError("http", f"{why.capitalize()}. Réessayez dans quelques minutes ou choisissez un autre modèle.") from None
                log.warning("%s : nouvelle tentative dans %s s", code, delay)
                time.sleep(delay)
        raise AssertionError("inaccessible")

    def _chat_anthropic(self, model, messages, timeout, max_tokens) -> str:
        system = "\n".join(m.text for m in messages if m.role == "system")
        msgs = []
        for m in messages:
            if m.role == "system":
                continue
            blocks = [{"type": "image", "source": {"type": "base64", "media_type": _mime(i), "data": b64(i)}} for i in m.images]
            blocks.append({"type": "text", "text": m.text})
            msgs.append({"role": m.role, "content": blocks})
        body = {"model": model, "max_tokens": max_tokens, "messages": msgs, "temperature": 0.1}
        if system:
            body["system"] = system
        resp = self._post(f"{self.base}/v1/messages", body, timeout)
        try:
            return "".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text")
        except (KeyError, TypeError):
            raise ProviderError("parse", "Réponse du fournisseur sans contenu exploitable.") from None


def _mime(data: bytes) -> str:
    return "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"
