"""Lo que se sabe de una prenda por la tienda, y cómo leer sus referencias."""
import re
from dataclasses import dataclass, field
from typing import Literal

from ..fotos import Clase


@dataclass
class Referencia:
    marca: Literal["Zara", "Mango"]
    ref: str
    color: str | None = None


@dataclass
class FichaTienda:
    marca: str | None
    referencia: str | None = None
    codigo_color: str | None = None
    nombre: str | None = None
    precio: float | None = None
    composicion: str | None = None
    descripcion: str | None = None
    enlace: str | None = None
    fotos: list[tuple[str, Clase]] = field(default_factory=list)


class TiendaBloquea(Exception):
    """La tienda no quiere servir la página. No se insiste: se pide una foto."""


def clase_zara(url: str) -> Clase:
    return "plano" if re.search(r"-e\d+\.", url) else "puesta"


def color_zara(url: str) -> str | None:
    m = re.search(r"/\d{8}(\d{3})-[a-z]\d*\.jpg", url)
    return m and m[1]


def fotos_zara(urls: list[str], color: str | None) -> tuple[str | None, list[tuple[str, Clase]]]:
    """Fotos oficiales de un solo color, con la de la prenda en plano primero."""
    buenas = list(dict.fromkeys(u for u in urls if u.startswith("https://static.zara.net/") and color_zara(u)))
    color = color or (color_zara(buenas[0]) if buenas else None)
    buenas = sorted((u for u in buenas if color_zara(u) == color), key=lambda u: clase_zara(u) != "plano")
    return color, [(u, clase_zara(u)) for u in buenas]


def titulo(texto: str | None) -> str | None:
    """Las tiendas gritan los nombres: «PANTALÓN BALLOON» pasa a «Pantalón balloon»."""
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return (texto.capitalize() if texto.isupper() else texto) or None


def leer_referencia(texto: str) -> Referencia | None:
    if m := re.search(r"(?<![\d/])(\d{4})\s*/\s*(\d{3})(?:\s*/\s*(\d{3}))?(?![\d/])", texto):
        return Referencia("Zara", f"{m[1]}/{m[2]}", m[3])
    if m := re.search(r"(?<!\d)0(\d{4})(\d{3})(\d{3})?(?!\d)", texto):  # como sale en la web y en el código de barras
        return Referencia("Zara", f"{m[1]}/{m[2]}", m[3])
    if m := re.search(r"(?<!\d)([1-9]\d{3}) ?(\d{4})(?:\s*[-/ ]\s*(\d{2}))?(?!\d)", texto):
        return Referencia("Mango", m[1] + m[2], m[3])
    return None


_CORTES = [("balloon", r"balloon|globo"), ("parachute", r"parachute|paraca[ií]das"), ("cargo", r"cargo"), ("oversize", r"over ?size[d]?"), ("boxy", r"boxy"),
           ("ancho", r"wide|ancho|baggy|loose"), ("relajado", r"relaxed|relajado|holgado"), ("slim", r"slim|skinny|ajustado"), ("recto", r"straight|recto"),
           ("regular", r"regular"), ("cropped", r"cropped")]


def corte_en_texto(texto: str | None) -> str | None:
    return next((c for c, patron in _CORTES if re.search(rf"\b(?:{patron})\b", texto or "", re.I)), None)
