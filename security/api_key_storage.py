"""Stockage des clés API.

Sous Windows : chiffrement DPAPI (lié au compte utilisateur Windows), via ctypes.
Les clés ne sont JAMAIS écrites en clair sur disque. Hors Windows, le stockage est
refusé (retourne False) plutôt que dégradé en clair.
"""
from __future__ import annotations

import base64
import ctypes
import json
import logging
import sys
from ctypes import wintypes
from pathlib import Path

from .. import paths

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform.startswith("win")


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array]:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_encrypt(data: bytes) -> bytes:
    if not IS_WINDOWS:
        raise OSError("DPAPI indisponible hors Windows")
    inb, _keep = _blob(data)
    out = _Blob()
    if not ctypes.windll.crypt32.CryptProtectData(  # type: ignore[attr-defined]
            ctypes.byref(inb), "Skydock", None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)  # type: ignore[attr-defined]


def dpapi_decrypt(data: bytes) -> bytes:
    if not IS_WINDOWS:
        raise OSError("DPAPI indisponible hors Windows")
    inb, _keep = _blob(data)
    out = _Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(  # type: ignore[attr-defined]
            ctypes.byref(inb), None, None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)  # type: ignore[attr-defined]


class ApiKeyStorage:
    """Fichier `secrets.json` contenant uniquement des valeurs chiffrées."""

    def __init__(self, path: Path | None = None, encrypt=dpapi_encrypt, decrypt=dpapi_decrypt):
        self._path = Path(path or paths.data_dir() / "secrets.json")
        self._enc, self._dec = encrypt, decrypt

    def _read(self) -> dict[str, str]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def set_key(self, provider: str, key: str) -> bool:
        try:
            token = base64.b64encode(self._enc(key.encode("utf-8"))).decode("ascii")
        except OSError:
            log.warning("chiffrement indisponible : clé non enregistrée")
            return False
        data = self._read()
        data[provider] = token
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data), encoding="utf-8")
        return True

    def get_key(self, provider: str) -> str | None:
        token = self._read().get(provider)
        if not token:
            return None
        try:
            return self._dec(base64.b64decode(token)).decode("utf-8")
        except (OSError, ValueError):
            log.warning("clé illisible pour %s", provider)
            return None

    def has_key(self, provider: str) -> bool:
        return provider in self._read()

    def delete_key(self, provider: str) -> None:
        data = self._read()
        if data.pop(provider, None) is not None:
            self._path.write_text(json.dumps(data), encoding="utf-8")

    @staticmethod
    def mask(key: str) -> str:
        return "•" * 8 + key[-4:] if len(key) > 8 else "•" * len(key)
