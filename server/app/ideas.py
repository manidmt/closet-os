"""Productos concretos para lo que falta. Los busca la IA en la web, y antes de enseñarlos se abre su ficha y se miran sus fotos."""
import io
import logging
import tempfile
from collections import Counter
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageDraw

from . import fotos, trabajos
from .db import transaccion
from .ia.base import Producto
from .prendas import Prenda
from .tiendas import pagina, red
from .tiendas.ficha import RECHAZAN, TiendaBloquea, marca_de_url
from .trabajador import MANEJADORES, Contexto

log = logging.getLogger("closet.ideas")
MAXIMO = 6
CADUCAN = timedelta(days=30)  # precios y tallas cambian
FOTOS_POR_PRODUCTO = 2
POR_TIENDA = 2
LADO_MINIMO = 200             # por debajo es una miniatura
_COLUMNAS, _CELDA = 4, 300
Busqueda = Literal["sin_buscar", "buscando", "listo", "nada", "fallo"]


@dataclass
class Idea:
    id: int
    nombre: str
    marca: str | None
    tienda: str
    precio: float | None
    enlace: str | None
    imagen: str | None   # en la tienda; solo se usa si no hay copia
    foto_id: int | None
    plano_id: int | None  # hecha con IA, solo para los outfits
    sola: bool           # la foto enseña la prenda sin nadie: sirve para dibujar outfits
    comprobada: bool     # se ha abierto su ficha
    porque: str
    vista: str


_CAMPOS = ", ".join(f.name for f in fields(Idea))


def _idea(fila) -> Idea:
    return Idea(**{**dict(fila), "sola": bool(fila["sola"]), "comprobada": bool(fila["comprobada"])})


def de(con, para: str) -> list[Idea]:
    """Primero las que se pueden ver con su ropa; dentro, de menos a más precio."""
    return [_idea(f) for f in con.execute(f"SELECT {_CAMPOS} FROM ideas WHERE para = ? ORDER BY sola DESC, precio IS NULL, precio, id", (para,))]


def obtener(con, idea_id: int) -> Idea:
    fila = con.execute(f"SELECT {_CAMPOS} FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    if not fila:
        raise LookupError("Esa idea ya no está: se ha vuelto a buscar")
    return _idea(fila)


def _claves(para: str) -> tuple[str, str]:
    return f"ideas:{para}", f"ideas_mirar:{para}"


def busqueda(con, para: str, hoy: date) -> Busqueda:
    estados = {f["estado"] for f in con.execute("SELECT estado FROM trabajos WHERE clave IN (?, ?)", _claves(para))}
    if estados & {"pendiente", "en_curso"}:
        return "buscando"
    if "error" in estados:
        return "fallo"
    if hay := de(con, para):
        return "listo" if hay[0].vista > (hoy - CADUCAN).isoformat() else "sin_buscar"
    return "nada" if estados else "sin_buscar"


def pedir(con, p: Prenda, hoy: date, otras: bool = False) -> Busqueda:
    """`p` es una compra posible, no una prenda suya. Con `otras` se busca de nuevo, sin repetir las que ya se han visto."""
    with transaccion(con):
        estado = busqueda(con, p.nombre, hoy)
        if estado == "buscando" or estado != "sin_buscar" and not otras:
            return estado
        _encolar(con, "buscar_ideas", 0, p.nombre, {"que": describir(p), "evitar": [i.enlace or i.nombre for i in de(con, p.nombre)] if otras else []})
    return "buscando"


def _encolar(con, tipo: str, paso: int, para: str, carga: dict) -> None:
    con.execute("DELETE FROM trabajos WHERE clave IN (?, ?) AND estado IN ('hecho', 'error')", _claves(para))
    # Con hora de salida va detrás de todo lo que no la lleva: una foto del día no espera a que acaben las búsquedas
    trabajos.encolar(con, tipo, {"para": para, **carga}, _claves(para)[paso], datetime.now())


def describir(p: Prenda) -> str:
    datos = (p.tono and f"color parecido a {p.tono}", p.corte and f"corte {p.corte}", p.tejido and f"de {p.tejido}", p.grosor and p.papel != "calzado" and f"grosor {p.grosor}")
    return f"{p.nombre} ({', '.join(d for d in datos if d)})"


def _marcas(con) -> list[str]:
    return [f["marca"] for f in con.execute("SELECT marca FROM prendas WHERE estado = 'activa' AND marca IS NOT NULL GROUP BY marca ORDER BY COUNT(*) DESC, marca LIMIT 8")]


def _tienda(url: str | None) -> str:
    return (urlsplit(url or "").hostname or "").removeprefix("www.")


def _cerradas(con) -> list[str]:
    """Las que no han dejado abrir alguna ficha: mejor buscar en otras."""
    return sorted({_tienda(f["enlace"]) for f in con.execute("SELECT enlace FROM ideas WHERE NOT comprobada AND enlace IS NOT NULL") if marca_de_url(f["enlace"]) not in RECHAZAN})


# --- Trabajos --------------------------------------------------------------------

def _buscar(ctx: Contexto, c: dict) -> None:
    productos = ctx.ia.buscar_productos(c["que"], _marcas(ctx.con), c["evitar"], _cerradas(ctx.con))
    if productos:
        with transaccion(ctx.con):
            # Aparte, para que entre una cosa y otra pueda pasar una foto del día, pero antes que las demás búsquedas
            trabajos.encolar(ctx.con, "mirar_ideas", {"para": c["para"], "que": c["que"], "productos": [vars(p) for p in productos]}, _claves(c["para"])[1], datetime.min)


def _mirar(ctx: Contexto, c: dict) -> None:
    no_dejan: set[str] = set()
    vistos = [v for p in c["productos"] if (v := _comprobar(ctx, Producto(**p), no_dejan))]
    buenas = _elegir(ctx, c["que"], vistos)
    if not buenas:
        return
    with transaccion(ctx.con):
        viejas = [f for i in de(ctx.con, c["para"]) for f in (i.foto_id, i.plano_id) if f]
        ctx.con.execute("DELETE FROM ideas WHERE para = ?", (c["para"],))
        for v in buenas:
            foto = fotos.guardar(ctx.con, v.foto, "plano" if v.sola else "puesta", "tienda") if v.foto else None
            p = v.producto
            ctx.con.execute("INSERT INTO ideas (para, nombre, marca, tienda, precio, enlace, imagen, foto_id, sola, comprobada, porque, vista) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (c["para"], p.nombre, p.marca, p.tienda, p.precio, p.url, p.imagen, foto and foto.id, v.sola, v.comprobada, p.porque, date.today().isoformat()))
        for foto_id in viejas:
            fotos.borrar(ctx.con, foto_id)
        if (nuevas := [i for i in de(ctx.con, c["para"]) if i.foto_id]) and not any(i.sola for i in nuevas):
            trabajos.encolar(ctx.con, "plano_idea", {"idea_id": nuevas[0].id, "que": c["que"]}, f"plano_idea:{nuevas[0].id}", datetime.now())


def _plano(ctx: Contexto, c: dict) -> None:
    """Con modelo no se puede dibujar un outfit: una en plano, que nunca sustituye a la foto de la tienda."""
    try:
        i = obtener(ctx.con, c["idea_id"])
    except LookupError:
        return  # mientras tanto se han buscado otras
    with tempfile.TemporaryDirectory(prefix="closet-plano-") as tmp:
        ctx.ia.generar_plano([fotos.para_ia(fotos.obtener(ctx.con, i.foto_id), ctx.ajustes.tapar_cara)], c["que"], salida := Path(tmp, "plano.png"))
        with transaccion(ctx.con):
            if ctx.con.execute("SELECT 1 FROM ideas WHERE id = ?", (i.id,)).fetchone():
                ctx.con.execute("UPDATE ideas SET plano_id = ? WHERE id = ?", (fotos.guardar(ctx.con, salida.read_bytes(), "plano", "ia").id, i.id))


@dataclass
class _Visto:
    producto: Producto
    comprobada: bool
    posibles: list[bytes]
    foto: bytes | None = None
    sola: bool = False


def _segura(url: str | None) -> str | None:
    url = (url or "").strip().replace("http://", "https://", 1)
    return url if urlsplit(url).scheme == "https" and urlsplit(url).hostname else None


def _comprobar(ctx: Contexto, p: Producto, no_dejan: set[str]) -> _Visto | None:
    """Lo que dice la propia ficha manda sobre lo que contó la búsqueda. A la tienda que no deja entrar no se vuelve: se apunta en `no_dejan`."""
    p.url, p.imagen = _segura(p.url), _segura(p.imagen)
    if p.url and marca_de_url(p.url) in RECHAZAN:  # ni sus páginas ni sus fotos: esas las pide el navegador del usuario
        return _Visto(p, False, []) if p.imagen else None
    urls, comprobada = [p.imagen], False
    if p.url and _tienda(p.url) not in no_dejan:
        try:
            cruda = pagina.abrir(p.url, ctx.navegador)
        except TiendaBloquea as e:
            log.info("Sin comprobar %s: %s", p.url, e)
            no_dejan.add(_tienda(p.url))
        except RuntimeError as e:  # no ha cargado
            log.info("Sin comprobar %s: %s", p.url, e)
        except ValueError as e:
            log.info("Descartada %s: %s", p.url, e)
            return None
        else:
            ficha = pagina.interpretar(cruda)
            if not ficha.nombre or ficha.precio is None or pagina.agotada(cruda):
                log.info("Descartada %s: no se vende", p.url)
                return None
            comprobada = True
            # Algunas dan el precio sin IVA en los datos y con IVA a la vista
            p.precio = p.precio if p.precio and pagina.precio_a_la_vista(p.precio, cruda.texto) else ficha.precio
            urls = [*(_segura(u) for u, _ in ficha.fotos[:FOTOS_POR_PRODUCTO]), p.imagen]
    posibles: dict[str, bytes] = {}
    for url in dict.fromkeys(filter(None, urls)):
        if len(posibles) < FOTOS_POR_PRODUCTO and (foto := _bajar(url)):
            posibles.setdefault(fotos.huella(foto), foto)
    return _Visto(p, comprobada, list(posibles.values())) if posibles else None


def _bajar(url: str) -> bytes | None:
    try:
        contenido = red.descargar_imagen(url)
        with Image.open(io.BytesIO(contenido)) as im:
            return contenido if min(im.size) >= LADO_MINIMO else None
    except (ValueError, OSError, httpx.HTTPError) as e:
        log.info("Foto descartada: %s", e)
        return None


def _elegir(ctx: Contexto, que: str, vistos: list[_Visto]) -> list[_Visto]:
    """Mira las fotos: fuera lo que no es lo pedido, y de cada producto, mejor la que lo enseña solo."""
    todas = [(v, f) for v in vistos for f in v.posibles]
    if todas:
        with tempfile.TemporaryDirectory(prefix="closet-ideas-") as tmp:
            _hoja([f for _, f in todas], hoja := Path(tmp, "productos.jpg"))
            miradas = {m.numero: m for m in ctx.ia.mirar_productos(hoja, que, len(todas))}
        for i, (v, foto) in enumerate(todas, 1):
            if (m := miradas.get(i)) and m.encaja and (not v.foto or m.sola and not v.sola):
                v.foto, v.sola = foto, m.sola
    buenas = sorted((v for v in vistos if v.foto or not v.posibles), key=lambda v: (not v.comprobada, not v.sola))
    cuantas, r = Counter(), []
    for v in buenas:
        cuantas[tienda := _tienda(v.producto.url) or v.producto.tienda] += 1
        if cuantas[tienda] <= POR_TIENDA:
            r.append(v)
    return r[:MAXIMO]


def _hoja(lista: list[bytes], destino: Path) -> None:
    im = Image.new("RGB", (_COLUMNAS * _CELDA, (len(lista) + _COLUMNAS - 1) // _COLUMNAS * (_CELDA + 28)), "white")
    dibujo = ImageDraw.Draw(im)
    for i, contenido in enumerate(lista):
        x, y = i % _COLUMNAS * _CELDA, i // _COLUMNAS * (_CELDA + 28)
        dibujo.text((x + 6, y + 3), str(i + 1), fill="black", font_size=22)
        foto = fotos.abrir(io.BytesIO(contenido))
        foto.thumbnail((_CELDA - 12, _CELDA - 6))
        im.paste(foto, (x + 6, y + 28))
    im.save(destino, "JPEG", quality=88)


MANEJADORES |= {"buscar_ideas": _buscar, "mirar_ideas": _mirar, "plano_idea": _plano}
