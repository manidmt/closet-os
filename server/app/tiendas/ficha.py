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
