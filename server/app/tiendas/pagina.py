"""Leer la ficha de una página de tienda, la visite el servidor o la mande el navegador del usuario."""
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit

from . import red
from .ficha import INDITEX, RECHAZAN, FichaTienda, TiendaBloquea, fotos_corte_ingles, fotos_inditex, leer_referencia, marca_de_url, titulo


@dataclass
class PaginaCruda:
    url: str
    jsonld: list[str] = field(default_factory=list)
    metas: dict[str, str] = field(default_factory=dict)
    texto: str = ""
    imagenes: list[str] = field(default_factory=list)


class _Lector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metas: dict[str, str] = {}
        self.jsonld: list[str] = []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._ld = tag == "script" and a.get("type") == "application/ld+json"
        clave = a.get("property") or a.get("name") or (f"itemprop:{a['itemprop']}" if a.get("itemprop") else None)
        valor = a.get("content") or (a.get("href") if tag == "link" else None)
        if clave and valor:
            self.metas.setdefault(clave, valor)

    def handle_data(self, data):
        if self._ld and data.strip():
            self.jsonld.append(data)

    def handle_endtag(self, tag):
        self._ld = False


def desde_html(url: str, html: str, texto: str) -> PaginaCruda:
    lector = _Lector()
    lector.feed(html)
    if composicion := _composicion_mango(html):
        texto = f"Composición: {composicion}\n{texto}"
    return PaginaCruda(url, lector.jsonld, lector.metas, texto)


def _composicion_mango(html: str) -> str | None:
    """Mango la lleva en los datos de la página, por partes; el forro se deja fuera."""
    html = html.replace('\\"', '"')
    partes = re.findall(r'"description":"([^"]+)","materials":(\[[^\]]*\])', html)
    for nombre, materiales in partes:
        if nombre.upper() in ("COMPOSICIÓN", "EXTERIOR", "TEJIDO PRINCIPAL"):
            return ", ".join(f"{m['percent']}% {_minusculas(m['description'])}" for m in json.loads(materiales))
    return None


def _minusculas(material: str) -> str:
    return "".join(t if t.startswith("(") else t.lower() for t in re.split(r"(\([^)]*\))", material))


def _composicion_en_texto(texto: str) -> str | None:
    trozo = r"\d{1,3} ?% ?[a-záéíóúüñ][a-záéíóúüñ ]*(?:\([^)]*\))?"
    m = re.search(rf"{trozo}(?:\s*[,;·/\n]\s*{trozo})*", texto, re.I)
    return re.sub(r"\s*[;·/\n]\s*", ", ", m[0]).strip() if m else None


def _producto(jsonld: list[str]) -> dict:
    def recorrer(nodo):
        if isinstance(nodo, list):
            for n in nodo:
                yield from recorrer(n)
        elif isinstance(nodo, dict):
            tipos = nodo.get("@type")
            if {"Product", "ProductGroup"} & set(tipos if isinstance(tipos, list) else [tipos]):
                yield nodo
            yield from recorrer(nodo.get("@graph", []))

    for bloque in jsonld:
        try:
            for producto in recorrer(json.loads(bloque)):
                return producto
        except ValueError:
            continue
    return {}


def _texto(valor) -> str | None:
    if isinstance(valor, dict):
        valor = valor.get("name") or valor.get("url") or valor.get("contentUrl")
    return str(valor).strip() or None if isinstance(valor, (str, int, float)) else None


def _numero(valor) -> float | None:
    m = re.search(r"\d+(?:[.,]\d{1,2})?", str(valor or ""))
    return float(m[0].replace(",", ".")) if m else None


def _precio(producto: dict, p: PaginaCruda) -> float | None:
    variantes = producto.get("hasVariant") or []
    for nodo in (producto, *(variantes if isinstance(variantes, list) else [variantes])):
        ofertas = nodo.get("offers") if isinstance(nodo, dict) else None
        for o in ofertas if isinstance(ofertas, list) else [ofertas]:
            if isinstance(o, dict) and (n := _numero(o.get("price") or o.get("lowPrice"))):
                return n
    if n := _numero(p.metas.get("itemprop:price") or p.metas.get("product:price:amount")):
        return n
    m = re.search(r"(\d+[.,]\d{2}) ?(?:€|EUR)", p.texto)
    return _numero(m[1]) if m else None


def agotada(p: PaginaCruda) -> bool:
    """Solo si la propia página dice que no queda ninguna talla."""
    estados = re.findall(r'"availability"\s*:\s*"[^"]*?(\w+)"', "\n".join(p.jsonld))
    return bool(estados) and not {"InStock", "LimitedAvailability", "PreOrder", "PreSale", "BackOrder", "OnlineOnly", "InStoreOnly"} & set(estados)


def precio_a_la_vista(precio: float, texto: str) -> bool:
    entero, _, centimos = f"{precio:.2f}".partition(".")
    return bool(re.search(rf"(?<![\d.,]){entero}{'(?:[.,]00)?' if centimos == '00' else f'[.,]{centimos}'}(?![\d]|[.,]\d)", texto))


def interpretar(p: PaginaCruda) -> FichaTienda:
    prod, metas = _producto(p.jsonld), p.metas
    nombre = _texto(prod.get("name")) or metas.get("itemprop:name") or metas.get("og:title")
    imagenes = prod.get("image") or [metas.get("og:image") or metas.get("itemprop:image")]
    imagenes = [urljoin(p.url, u) for u in map(_texto, imagenes if isinstance(imagenes, list) else [imagenes]) if u] + p.imagenes
    f = FichaTienda(
        marca=titulo(_texto(prod.get("brand")) or metas.get("og:site_name")), referencia=_texto(prod.get("sku") or prod.get("mpn")) or metas.get("itemprop:mpn"),
        nombre=titulo(nombre), precio=_precio(prod, p), composicion=_composicion_en_texto(p.texto),
        descripcion=_texto(prod.get("description")) or metas.get("description") or metas.get("og:description"), enlace=p.url)
    marca = marca_de_url(p.url)
    if marca in INDITEX:
        ref = (leer_referencia(p.texto) if marca == "Zara" else None) or leer_referencia(urlsplit(p.url).path)
        f.marca, f.referencia, color = marca, ref and ref.ref, (ref and ref.color) or color_en_url(p.url)
        f.codigo_color, f.fotos = fotos_inditex(marca, imagenes, color)
    elif marca == "El Corte Inglés":
        f.marca = marca
        f.referencia, f.fotos = fotos_corte_ingles(imagenes)
    elif marca == "Mango":
        f.marca = "Mango"
        if m := re.search(r"/(\d{8})(?:/(\d{2}))?(?:/|$)", urlsplit(p.url).path):
            f.referencia, f.codigo_color = m[1], m[2]
        f.fotos = [(u, "puesta") for u in dict.fromkeys(imagenes)]
    else:
        f.fotos = [(u, "puesta") for u in dict.fromkeys(imagenes)][:6]
    return f


def color_en_url(url: str) -> str | None:
    """Pull&Bear lo lleva como colorId=401."""
    color = parse_qs(urlsplit(url).query).get("colorId", [""])[0]
    return color if re.fullmatch(r"\d{3}", color) else None


class Navegador:
    """Chromium del sistema, abierto solo lo que dura la visita."""

    def visitar(self, url: str) -> tuple[int, str, str, str]:
        from playwright.sync_api import Error, sync_playwright
        try:
            with sync_playwright() as p:
                b = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
                try:
                    pag = b.new_page(locale="es-ES")
                    r = pag.goto(url, wait_until="domcontentloaded", timeout=30_000)
                    pag.wait_for_timeout(4000)
                    return r.status if r else 0, pag.content(), pag.inner_text("body"), pag.url
                finally:
                    b.close()
        except Error as e:
            raise RuntimeError(f"No se pudo abrir la página: {e.message.splitlines()[0]}") from e


def abrir(url: str, navegador) -> PaginaCruda:
    if (marca := marca_de_url(url)) in RECHAZAN:
        raise TiendaBloquea(f"{marca} no deja abrir sus páginas desde aquí")
    red.comprobar_publica(url)
    estado, html, texto, final = navegador.visitar(url)
    if estado in (401, 403, 429):
        raise TiendaBloquea(f"La tienda no deja abrir la página ({estado})")
    if estado >= 400:
        raise ValueError(f"La página no existe o falló ({estado})")
    return desde_html(final, html, texto)
