"""Medir el color de una prenda en su foto y ponerle nombre."""
from pathlib import Path

import cv2
import numpy as np

from .fotos import Caja, Clase, abrir
from .vocabulario import TONOS

_LADO = 400
_TOLERANCIA = 3  # salto máximo entre píxeles vecinos dentro del fondo


def _lab(rgb) -> np.ndarray:
    return cv2.cvtColor(np.float32(rgb).reshape(1, -1, 3) / 255, cv2.COLOR_RGB2LAB)[0]


def _rgb(hexa: str) -> list[int]:
    return [int(hexa[i:i + 2], 16) for i in (1, 3, 5)]


def distancia(a: str, b: str) -> float:
    return float(np.linalg.norm(_lab(_rgb(a)) - _lab(_rgb(b))))


def nombrar(hexa: str) -> str:
    luz, a, b = _lab(_rgb(hexa))[0]
    # En lo muy oscuro manda el brillo y un marino acaba llamándose negro: si tira a azul, solo compite con azules
    azulado = luz < 22 and b < -3.5 and abs(a) < -b
    return min((n for n in TONOS if not azulado or n.startswith("azul")), key=lambda n: distancia(hexa, TONOS[n]))


def _centro(px: np.ndarray, caja: Caja | None, parte: float = 0.4) -> np.ndarray:
    h, w = px.shape[:2]
    izq, arr, der, aba = caja or (0, 0, 100, 100)
    cx, cy, mw, mh = (izq + der) / 200 * w, (arr + aba) / 200 * h, (der - izq) / 200 * w * parte, (aba - arr) / 200 * h * parte
    zona = px[max(0, int(cy - mh)):int(cy + mh) + 1, max(0, int(cx - mw)):int(cx + mw) + 1]
    return zona.reshape(-1, 3) if zona.size else px.reshape(-1, 3)


def _sin_fondo(px: np.ndarray) -> np.ndarray:
    """Rellena desde los bordes el fondo liso y devuelve los píxeles que quedan."""
    h, w = px.shape[:2]
    suave = cv2.medianBlur(px, 5)
    mascara = np.zeros((h + 2, w + 2), np.uint8)
    borde = [(x, y) for x in range(0, w, 8) for y in (0, h - 1)] + [(x, y) for y in range(0, h, 8) for x in (0, w - 1)]
    for punto in borde:
        if not mascara[punto[1] + 1, punto[0] + 1]:
            cv2.floodFill(suave, mascara, punto, 0, (_TOLERANCIA,) * 3, (_TOLERANCIA,) * 3, 4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
    prenda = cv2.erode((mascara[1:-1, 1:-1] == 0).astype(np.uint8), np.ones((5, 5)))
    return px[prenda == 1] if prenda.mean() > 0.03 else _centro(px, None)


def medir(ruta: Path, clase: Clase, caja: Caja | None = None) -> str:
    im = abrir(ruta)
    im.thumbnail((_LADO, _LADO))
    px = np.asarray(im)
    if clase == "tejido":  # un cuadrado en el centro: algunas tiendas la sirven con márgenes blancos
        h, w = px.shape[:2]
        r = max(1, int(min(h, w) * 0.4))
        zona = px[max(0, h // 2 - r):h // 2 + r, max(0, w // 2 - r):w // 2 + r].reshape(-1, 3)
    elif clase == "plano":
        zona = _sin_fondo(px)
    else:
        zona = _centro(px, caja)
    return "#%02x%02x%02x" % tuple(int(v) for v in np.median(zona, axis=0))
