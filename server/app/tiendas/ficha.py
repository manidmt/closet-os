"""Lo que se sabe de una prenda por la tienda, y cómo leer sus referencias."""
import re
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlsplit

from ..fotos import Clase


Marca = Literal["Zara", "Mango", "Massimo Dutti", "Pull&Bear", "El Corte Inglés"]
# Mismo grupo, mismas referencias y mismos nombres de foto: dominio, servidor de fotos y prefijo de la referencia en la URL
INDITEX = {"Zara": ("zara.com", "static.zara.net", "p0"), "Massimo Dutti": ("massimodutti.com", "static.massimodutti.net", "l0"), "Pull&Bear": ("pullandbear.com", "static.pullandbear.net", "l0")}
DOMINIOS = {**{m: d for m, (d, _, _) in INDITEX.items()}, "Mango": "mango.com", "El Corte Inglés": "elcorteingles.es"}
RECHAZAN = {*INDITEX, "El Corte Inglés"}  # no atienden al servidor: ni se visitan, y las fotos las baja el navegador del usuario


@dataclass
class Referencia:
    marca: Marca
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
    m = re.search(r"/\d{8}(\d{3})-[a-zA-Z]\d*\.jpg", url)
    return m and m[1]


def es_de(url: str, dominio: str) -> bool:
    return f".{urlsplit(url).hostname or ''}".endswith("." + dominio)


def marca_de_url(url: str) -> Marca | None:
    return next((m for m, d in DOMINIOS.items() if es_de(url, d)), None)


def fotos_inditex(marca: str, urls: list[str], color: str | None) -> tuple[str | None, list[tuple[str, Clase]]]:
    """Fotos oficiales de un solo color, con la de la prenda en plano primero."""
    buenas = list(dict.fromkeys(u for u in urls if u.startswith(f"https://{INDITEX[marca][1]}/") and color_zara(u)))
    if marca != "Zara":  # piden 4000 px, y la «-r» es la muestra de color del botón
        buenas = sorted((re.sub(r"([?&]w=)\d{4}\b", r"\g<1>1500", u) for u in buenas if not re.search(r"-r\d*\.jpg", u)), key=lambda u: re.search(r"-[a-zA-Z]\d*\.jpg", u)[0])
    color = color or (color_zara(buenas[0]) if buenas else None)
    buenas = sorted((u for u in buenas if color_zara(u) == color), key=lambda u: clase_zara(u) != "plano")
    return color, [(u, clase_zara(u)) for u in buenas]


def fotos_corte_ingles(urls: list[str], ref: str | None = None) -> tuple[str | None, list[tuple[str, Clase]]]:
    """Las fotos llevan la referencia en el nombre, así que también sirven para saberla. La «-s0» es la prenda sola y la «-s1», el tejido de cerca."""
    vistas = {u: (m[1], m[2]) for u in urls if (m := re.fullmatch(r"https://dam\.elcorteingles\.es/producto/www-(\d{15})-(s?\d+)\.jpg(?:\?.*)?", u))}
    ref = ref or next((r for r, _ in vistas.values()), None)
    clase = {"s0": "plano", "s1": "tejido"}
    fotos = [(u, clase.get(vistas[u][1], "puesta")) for u in sorted(vistas) if vistas[u][0] == ref]
    return ref, sorted(fotos, key=lambda f: ("plano", "puesta", "tejido").index(f[1]))


def titulo(texto: str | None) -> str | None:
    """Las tiendas gritan los nombres: «PANTALÓN BALLOON» pasa a «Pantalón balloon»."""
    texto = re.sub(r"\s+", " ", texto or "").strip()
    return (texto.capitalize() if texto.isupper() else texto) or None


def _marca_inditex(texto: str) -> Marca:
    """Zara, Pull&Bear y Massimo Dutti numeran igual: sin más pistas, Zara."""
    if re.search(r"pull\s*(?:&|and|y)?\s*bear", texto, re.I):
        return "Pull&Bear"
    return "Massimo Dutti" if re.search(r"massimo\s*dutti", texto, re.I) else "Zara"


def leer_referencia(texto: str) -> Referencia | None:
    if m := re.search(r"(?<!\d)(00\d{13})(?:\d{3})?(?!\d)", texto):  # ya incluye el color; las tres últimas cifras son la talla
        return Referencia("El Corte Inglés", m[1])
    if m := re.search(r"(?<![\d/])(\d{4})\s*/\s*(\d{3})(?:\s*/\s*(\d{3}))?(?![\d/])", texto):
        return Referencia(_marca_inditex(texto), f"{m[1]}/{m[2]}", m[3])
    if m := re.search(r"(?<!\d)0(\d{4})(\d{3})(\d{3})?(?!\d)", texto):  # como sale en la web y en el código de barras
        return Referencia(_marca_inditex(texto), f"{m[1]}/{m[2]}", m[3])
    if m := re.search(r"(?<!\d)([1-9]\d{3}) ?(\d{4})(?:\s*[-/ ]\s*(\d{2}))?(?!\d)", texto):
        return Referencia("Mango", m[1] + m[2], m[3])
    return None


_CORTES = [("balloon", r"balloon|globo"), ("parachute", r"parachute|paraca[ií]das"), ("cargo", r"cargo"), ("oversize", r"over ?size[d]?"), ("boxy", r"boxy"),
           ("ancho", r"wide|ancho|baggy|loose"), ("relajado", r"relaxed|relajado|holgado"), ("slim", r"slim|skinny|ajustado"), ("recto", r"straight|recto"),
           ("regular", r"regular"), ("cropped", r"cropped")]


def corte_en_texto(texto: str | None) -> str | None:
    return next((c for c, patron in _CORTES if re.search(rf"\b(?:{patron})\b", texto or "", re.I)), None)
