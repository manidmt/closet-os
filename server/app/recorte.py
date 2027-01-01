"""Quitar el fondo liso de una foto en plano, también cuando la prenda es casi del color del fondo."""
import cv2
import numpy as np
from PIL import Image

_LADO = 640
_MINIMO = 3.0       # diferencia con el fondo para ser algo: prenda o sombra
_MAS_CLARO = 1.2    # una sombra es el mismo fondo, solo que más oscuro: lo más claro o de otro color es prenda
_MISMO_COLOR = 0.9   # con 1,2 ya se come suelas y ribetes claros
_CONTRASTE = 25
_RUIDO_LISO = 0.9   # las fotos de estudio no pasan de 0,75; una cama, un espejo o una pared con textura, de 1,1
_SOMBRA_MAXIMA = 0.6  # si la «sombra» ocupa más que esto, es una prenda blanca sobre blanco y lo que destaca es su dibujo
_HALO = 5           # el estudio suele tener más luz detrás del modelo


def _fondo(lab: np.ndarray) -> tuple[np.ndarray, float]:
    """El fondo que habría detrás, calculado desde el borde de la foto (suele tener un degradado), y cuánto varía."""
    h, w = lab.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    x, y = xx / w - 0.5, yy / h - 0.5
    base = np.stack([np.ones_like(x), x, y, x * y, x * x, y * y], -1)
    ancho = max(4, int(min(h, w) * 0.025))
    borde = np.ones((h, w), bool)
    borde[ancho:-ancho, ancho:-ancho] = False
    puntos, valores = base[borde], lab[borde]
    vale = np.ones(len(puntos), bool)
    for _ in range(5):  # la prenda puede tocar el borde: lo que se sale del fondo deja de contar
        coef, *_ = np.linalg.lstsq(puntos[vale], valores[vale], rcond=None)
        resto = np.linalg.norm(valores - puntos @ coef, axis=1)
        vale = resto < max(1.5, 2.5 * float(np.median(resto)))
    return base @ coef, float(np.median(resto[vale]))


def _sin_huecos(m: np.ndarray) -> np.ndarray:
    con_borde = np.pad(m, 2)
    cv2.floodFill(con_borde, None, (0, 0), 1)
    return (m | (con_borde[2:-2, 2:-2] == 0)).astype(np.uint8)


def _grandes(m: np.ndarray, parte: float = 0.12) -> np.ndarray:
    n, etiquetas, datos, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return m
    areas = datos[1:, cv2.CC_STAT_AREA]
    return np.isin(etiquetas, 1 + np.flatnonzero(areas > areas.max() * parte)).astype(np.uint8)


def _elipse(lado: int) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lado, lado))


def _sin_sombras(todo: np.ndarray, prenda: np.ndarray, luz: np.ndarray, color: np.ndarray, ruido: float) -> np.ndarray:
    """Quita de `todo` los trozos que no son prenda segura y tienen el color del fondo, más oscuro."""
    dudas = cv2.morphologyEx(todo & (1 - prenda), cv2.MORPH_OPEN, np.ones((3, 3)))
    n, trozos = cv2.connectedComponents(dudas)
    todo = todo.copy()
    for i in range(1, n):
        trozo = trozos == i
        if np.median(color[trozo]) < _MISMO_COLOR + ruido and np.median(luz[trozo]) < -_MAS_CLARO:
            todo[trozo] = 0
    return todo


def _sin_halo(prenda: np.ndarray, lejos: np.ndarray) -> np.ndarray:
    """Si la prenda destaca del fondo, lo que apenas se distingue de él es luz del estudio. Una prenda clara se queda entera."""
    firme = _sin_huecos(cv2.morphologyEx((prenda & (lejos > _CONTRASTE)).astype(np.uint8), cv2.MORPH_CLOSE, _elipse(7)))
    if firme.sum() < 0.3 * prenda.sum():
        return prenda
    dudas = cv2.morphologyEx(prenda & (1 - firme), cv2.MORPH_OPEN, np.ones((3, 3)))
    n, trozos = cv2.connectedComponents(dudas)
    prenda = prenda.copy()
    for i in range(1, n):
        if np.median(lejos[trozos == i]) < _HALO:
            prenda[trozos == i] = 0
    return prenda


def recortar_fondo(im: Image.Image, lado: int = _LADO) -> Image.Image | None:
    """La prenda sola, con transparencia y ajustada a su tamaño. Nada si la foto no tiene un fondo liso que quitar.

    La silueta se busca siempre en pequeño; `lado` es la resolución a la que sale.
    """
    grande = im.copy()
    grande.thumbnail((lado, lado))
    im = im.copy()
    im.thumbnail((_LADO, _LADO))
    px = np.asarray(im)
    lab = cv2.cvtColor(cv2.bilateralFilter(px, 7, 18, 5).astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    fondo, ruido = _fondo(lab)
    if ruido > _RUIDO_LISO:
        return None
    resto = lab - fondo
    luz, color, lejos = resto[..., 0], np.linalg.norm(resto[..., 1:], axis=2), np.linalg.norm(resto, axis=2)
    minimo = max(_MINIMO, 4 * ruido)
    claro = luz > max(_MAS_CLARO, 3 * ruido)

    def cerrar(m: np.ndarray) -> np.ndarray:
        return _sin_huecos(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, _elipse(7)))

    todo = _grandes(cerrar(claro | (lejos > minimo)))
    if not todo.any() or todo.mean() > 0.9:
        return None
    prenda = _sin_sombras(todo, cerrar(claro | (color > minimo) | (lejos > _CONTRASTE)), luz, color, ruido)
    if prenda.sum() < (1 - _SOMBRA_MAXIMA) * todo.sum():
        prenda = todo
    prenda = _sin_halo(prenda, lejos)
    prenda = _sin_huecos(cv2.morphologyEx(np.pad(prenda, 12), cv2.MORPH_CLOSE, _elipse(21))[12:-12, 12:-12]) & todo  # los mordiscos del borde
    prenda = _grandes(cv2.morphologyEx(prenda, cv2.MORPH_OPEN, _elipse(5)))
    if not prenda.any():
        return None
    filas, columnas = np.nonzero(prenda)
    alfa = cv2.GaussianBlur(cv2.erode(prenda * 255, np.ones((3, 3))), (0, 0), 0.8)
    caja = (columnas.min(), filas.min(), columnas.max() + 1, filas.max() + 1)
    if grande.size != im.size:
        escala = grande.width / im.width, grande.height / im.height
        caja = tuple(round(v * escala[i % 2]) for i, v in enumerate(caja))
        px, alfa = np.asarray(grande), cv2.resize(alfa, grande.size, interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(np.dstack([px, alfa]), "RGBA").crop(caja)
