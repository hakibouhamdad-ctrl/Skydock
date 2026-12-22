"""Types communs aux fournisseurs d'IA."""
from __future__ import annotations

import base64
import json
import logging
import socket
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


class ProviderError(Exception):
    """kind : offline | auth | model | timeout | http | parse | config"""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass
class Msg:
    role: str                       # system | user | assistant
    text: str
    images: list[bytes] = field(default_factory=list)     # PNG/JPEG bruts


@dataclass
class ModelInfo:
    name: str
    size_bytes: int = 0
    vision: bool | None = None      # None = inconnu
    vision_source: str = ""         # metadata | heuristic | ""
    loaded: bool | None = None      # Ollama : en mémoire ?
    details: str = ""


@dataclass
class ProviderStatus:
    ok: bool
    message: str
    version: str = ""


class Provider(ABC):
    key: str = ""
    label: str = ""
    is_local: bool = False

    @abstractmethod
    def check(self) -> ProviderStatus: ...

    @abstractmethod
    def list_models(self) -> list[ModelInfo]: ...

    @abstractmethod
    def chat(self, model: str, messages: list[Msg], *, json_mode: bool = False,
             timeout: float = 120.0, max_tokens: int = 1024) -> str: ...


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def http_json(url: str, *, method: str = "GET", headers: dict[str, str] | None = None,
              body: dict | None = None, timeout: float = 30.0) -> dict:
    """Appel HTTP JSON (stdlib). Erreurs converties en ProviderError ; aucun secret n'est journalisé."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "Skydock")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:  # noqa: BLE001
            pass
        kind = "auth" if e.code in (401, 403) else "model" if e.code == 404 else "http"
        raise ProviderError(kind, f"HTTP {e.code}: {_extract_error(detail) or e.reason}") from None
    except (socket.timeout, TimeoutError):
        raise ProviderError("timeout", "Délai dépassé : le modèle n'a pas répondu à temps.") from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise ProviderError("timeout", "Délai dépassé : le modèle n'a pas répondu à temps.") from None
        raise ProviderError("offline", f"Connexion impossible : {e.reason}") from None
    except (ConnectionError, OSError) as e:
        raise ProviderError("offline", f"Connexion impossible : {e}") from None
    try:
        return json.loads(raw.decode("utf-8")) if raw else {}
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ProviderError("parse", "Réponse du serveur illisible (JSON invalide).") from None


def _extract_error(detail: str) -> str:
    try:
        j = json.loads(detail)
        err = j.get("error", j)
        if isinstance(err, dict):
            return str(err.get("message") or err)[:300]
        return str(err)[:300]
    except (json.JSONDecodeError, AttributeError):
        return detail[:200]
