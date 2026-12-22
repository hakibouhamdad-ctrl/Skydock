"""Capture d'écran (MSS) avec mise à l'échelle pour le modèle. Aucune capture n'est faite sans appel explicite."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PyQt6.QtGui import QImage

log = logging.getLogger(__name__)
THUMB_W, THUMB_H = 64, 36


@dataclass
class RawShot:
    data: bytes          # BGRA
    width: int
    height: int
    left: int = 0
    top: int = 0


@dataclass
class Capture:
    png: bytes
    width: int           # taille de l'image envoyée au modèle
    height: int
    real_width: int      # taille réelle en pixels physiques
    real_height: int
    origin_x: int        # coin haut-gauche de l'écran capturé dans le bureau virtuel
    origin_y: int
    scale: float         # réel = envoyé × scale
    thumb: bytes         # miniature 64×36 en niveaux de gris (détection de changements)
    ts: float


def mss_grab(monitor_index: int = 1) -> RawShot:
    import mss
    with mss.mss() as sct:
        idx = monitor_index if 0 <= monitor_index < len(sct.monitors) else 1
        shot = sct.grab(sct.monitors[idx])
        return RawShot(bytes(shot.bgra), shot.width, shot.height, shot.left, shot.top)


class ScreenCapture:
    def __init__(self, max_dimension: int = 1280, monitor_index: int = 1,
                 grab: Callable[[int], RawShot] | None = None) -> None:
        self.max_dimension, self.monitor_index = max_dimension, monitor_index
        self._grab = grab or mss_grab

    def capture(self) -> Capture:
        raw = self._grab(self.monitor_index)
        img = QImage(raw.data, raw.width, raw.height, raw.width * 4, QImage.Format.Format_RGB32).copy()
        longest = max(raw.width, raw.height)
        scale = 1.0
        if longest > self.max_dimension:
            scale = longest / self.max_dimension
            img = img.scaled(round(raw.width / scale), round(raw.height / scale),
                             Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        thumb = img.scaled(THUMB_W, THUMB_H, Qt.AspectRatioMode.IgnoreAspectRatio,
                           Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)
        tb = bytes(thumb.constBits().asarray(thumb.sizeInBytes()))
        # le tampon peut avoir du bourrage de fin de ligne : on recompacte
        bpl = thumb.bytesPerLine()
        tb = b"".join(tb[r * bpl: r * bpl + THUMB_W] for r in range(THUMB_H))
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        return Capture(png=bytes(ba), width=img.width(), height=img.height(), real_width=raw.width,
                       real_height=raw.height, origin_x=raw.left, origin_y=raw.top, scale=scale,
                       thumb=tb, ts=time.time())
