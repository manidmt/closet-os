"""Dar de alta una prenda con lo mínimo: una referencia, un enlace, una página abierta o una foto.

El borrador se crea al momento; lo lento (tiendas, IA) va a la cola y lo completa después.
"""
import logging
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx

from . import fotos, prendas, tono, trabajos
from .db import transaccion
from .fotos import Clase, Foto
from .ia.base import Vista
from .prendas import Prenda
from .tiendas import mango, pagina, red, zara
from .tiendas.ficha import DOMINIOS, INDITEX, RECHAZAN, FichaTienda, Referencia, TiendaBloquea, corte_en_texto, leer_referencia, marca_de_url, titulo
from .tiendas.pagina import PaginaCruda, color_en_url
from .trabajador import MANEJADORES, Contexto
from .vocabulario import OPCIONES, normal

log = logging.getLogger("closet.altas")
MAX_FOTOS_TIENDA = 8
MAX_FOTOS_PLANO = 4
Siguiente = Literal["esperar", "bajar_fotos", "elegir_color", "pedir_foto", "completa"]


@dataclass
class ResultadoAlta:
    prenda: Prenda | None
    siguiente: Siguiente
    ya_existe: list[Prenda] = field(default_factory=list)
    enlace: str | None = None
    colores: list[tuple[str, str]] = field(default_factory=list)  # código y foto


# --- Entradas -----------------------------------------------------------------

def desde_texto(ctx: Contexto, texto: str, forzar: bool = False, datos: dict | None = None, color: str | None = None) -> ResultadoAlta:
    """`datos` es lo que ya sabe el usuario, por ejemplo de un pedido. `color`, el nombre que le da la tienda: vale hasta que se mida el tono."""
    datos = datos or {}
    prendas.validar(ctx.con, datos)
    r = _desde_texto(ctx, texto.strip(), forzar, ", ".join(filter(None, (datos.get("nombre"), color))) or None)
    if r.prenda and (datos or color):
        with transaccion(ctx.con):
            prendas.actualizar(ctx.con, r.prenda.id, datos, "usuario")
            prendas.actualizar(ctx.con, r.prenda.id, {"corte": corte_en_texto(datos.get("nombre"))}, "tienda")
            prendas.actualizar(ctx.con, r.prenda.id, {"tono": color}, "foto")
        return situacion(ctx.con, r.prenda.id)
    return r


def _desde_texto(ctx: Contexto, texto: str, forzar: bool, pista: str | None) -> ResultadoAlta:
    if m := re.search(r"https?://\S+", texto):
        return _desde_enlace(ctx, m[0], forzar, pista)
    ref = leer_referencia(texto)
    if not ref:
        raise ValueError("No reconozco ninguna referencia ni enlace. Ejemplos: 4860/106/505 (Zara), 87070616-56 (Mango), Pull&Bear 7232/542")
    return _desde_referencia(ctx, ref, forzar, pista)


def _desde_referencia(ctx: Contexto, ref: Referencia, forzar: bool, pista: str | None, enlace: str | None = None) -> ResultadoAlta:
    if not forzar and (iguales := prendas.por_referencia(ctx.con, ref.marca, ref.ref, ref.color)):
        return ResultadoAlta(None, "completa", iguales)
    if ref.marca == "Mango" and not ref.color:
        if colores := mango.colores(ref.ref):
            return ResultadoAlta(None, "elegir_color", colores=[(c, mango.foto(ref.ref, c)) for c in colores])
    with transaccion(ctx.con):
        p = _borrador(ctx, {"marca": ref.marca, "referencia": ref.ref, "codigo_color": ref.color, "enlace": enlace}, "tienda")
        if ref.marca == "Mango" and not ref.color:
            prendas.anotar(ctx.con, p.id, {"aviso": "Mango ya no tiene fotos de esta referencia. Sube una foto tuya."})
        else:
            _encolar_referencia(ctx, p.id, ref, pista)
    return situacion(ctx.con, p.id)


def _desde_enlace(ctx: Contexto, url: str, forzar: bool, pista: str | None) -> ResultadoAlta:
    marca = marca_de_url(url)
    if marca in INDITEX and (ref := leer_referencia(urlsplit(url).path)):
        return _desde_referencia(ctx, Referencia(marca, ref.ref, ref.color or color_en_url(url)), forzar, pista, url)
    if not forzar and (iguales := con_enlace(ctx, url)):
        return ResultadoAlta(None, "completa", iguales)
    red.comprobar_publica(url)
    with transaccion(ctx.con):
        p = _borrador(ctx, {"enlace": url}, "tienda")
        trabajos.encolar(ctx.con, "alta_enlace", {"prenda_id": p.id, "url": url}, f"enlace:{p.id}")
    return situacion(ctx.con, p.id)


def desde_pagina(ctx: Contexto, p: PaginaCruda, forzar: bool = False) -> ResultadoAlta:
    """La página que el usuario tiene abierta en su navegador, leída por el marcador."""
    ficha = pagina.interpretar(p)
    if not ficha.nombre and not ficha.fotos:
        raise ValueError("En esa página no veo ninguna prenda")
    iguales = prendas.por_referencia(ctx.con, ficha.marca, ficha.referencia, ficha.codigo_color) if ficha.marca and ficha.referencia else con_enlace(ctx, p.url)
    if iguales and not forzar:
        return ResultadoAlta(None, "completa", iguales)
    with transaccion(ctx.con):
        nueva = _borrador(ctx, {}, "tienda")
        _aplicar_ficha(ctx, nueva.id, ficha)
        if ficha.marca not in RECHAZAN and ficha.fotos:
            trabajos.encolar(ctx.con, "bajar_fotos", {"prenda_id": nueva.id, "fotos": ficha.fotos}, f"fotos:{nueva.id}")
    return situacion(ctx.con, nueva.id)


def desde_producto(ctx: Contexto, datos: dict, clase: Clase, contenido: bytes) -> ResultadoAlta:
    """Algo de una tienda que ya se ha mirado: hay datos y foto, y no hace falta volver."""
    with transaccion(ctx.con):
        p = _borrador(ctx, datos, "tienda")
        _guardar_de_tienda(ctx, p.id, fotos.huella(contenido), clase, contenido)
        _encolar_analisis(ctx, p.id)
    return situacion(ctx.con, p.id)


def desde_foto(ctx: Contexto, foto_id: int, modo: Literal["prenda", "etiqueta", "captura"], prenda_id: int | None = None) -> ResultadoAlta:
    clave = f"foto:{foto_id}:{modo}"
    if ya := ctx.con.execute("SELECT json_extract(carga, '$.prenda_id') AS pid FROM trabajos WHERE clave = ?", (clave,)).fetchone():
        return situacion(ctx.con, ya["pid"])  # el móvil la ha enviado dos veces
    with transaccion(ctx.con):
        if prenda_id is None:
            anterior = fotos.obtener(ctx.con, foto_id).prenda_id
            prenda_id = anterior or _borrador(ctx, {}, "foto").id
        prendas.obtener(ctx.con, prenda_id)
        ctx.con.execute("UPDATE fotos SET prenda_id = ? WHERE id = ?", (prenda_id, foto_id))
        prendas.anotar(ctx.con, prenda_id, {"aviso": None, **({"fotos_pendientes": []} if modo == "captura" else {})})
        _elegir_principal(ctx.con, prenda_id)
        trabajos.encolar(ctx.con, "analizar_foto", {"prenda_id": prenda_id, "foto_id": foto_id, "modo": modo}, clave)
    return situacion(ctx.con, prenda_id)


def foto_de_tienda(ctx: Contexto, prenda_id: int, url: str, contenido: bytes, pegada: bool = False) -> Prenda:
    """Una foto de la ficha que ha bajado el navegador del usuario. `pegada`: la ha copiado a mano, y puede que no copie más."""
    with transaccion(ctx.con):
        pendientes = prendas.obtener(ctx.con, prenda_id).fotos_pendientes
        clase = next((c for u, c in pendientes if u == url), None)
        if clase is None:
            raise ValueError("Esa foto no es de la ficha de esta prenda")
        if pegada:
            _sin_repetir(ctx, prenda_id, contenido)
        _guardar_de_tienda(ctx, prenda_id, url, clase, contenido)
        quedan = [par for par in pendientes if par[0] != url]
        prendas.anotar(ctx.con, prenda_id, {"fotos_pendientes": quedan})
        if pegada or not quedan:
            _encolar_analisis(ctx, prenda_id)
    return prendas.obtener(ctx.con, prenda_id)


def foto_pegada(ctx: Contexto, prenda_id: int, contenido: bytes) -> Prenda:
    """Una foto de la prenda copiada de cualquier web."""
    with transaccion(ctx.con):
        prendas.obtener(ctx.con, prenda_id)
        _sin_repetir(ctx, prenda_id, contenido)
        _guardar_de_tienda(ctx, prenda_id, fotos.huella(contenido), "puesta", contenido)
        prendas.anotar(ctx.con, prenda_id, {"aviso": None})
        _encolar_analisis(ctx, prenda_id)
    return prendas.obtener(ctx.con, prenda_id)


def _sin_repetir(ctx: Contexto, prenda_id: int, contenido: bytes) -> None:
    if any(f.ruta.stem == fotos.huella(contenido) for f in fotos.de_prenda(ctx.con, prenda_id)):
        raise ValueError("Esa foto ya la tienes. Copia la otra antes de pegar.")


def pedir_mas_fotos(ctx: Contexto, prenda_id: int) -> int:
    """Vuelve a mirar en la tienda por si hay más vistas de la prenda, y mide las fotos que falten por medir."""
    p = prendas.obtener(ctx.con, prenda_id)
    if p.marca not in DOMINIOS or not p.referencia:
        raise ValueError("Para buscar más fotos hacen falta la tienda y la referencia")
    ctx.con.execute("DELETE FROM trabajos WHERE clave = ? AND estado IN ('hecho', 'error')", (f"mas_fotos:{prenda_id}",))
    return trabajos.encolar(ctx.con, "mas_fotos", {"prenda_id": prenda_id}, f"mas_fotos:{prenda_id}")


def situacion(con, prenda_id: int) -> ResultadoAlta:
    p = prendas.obtener(con, prenda_id)
    en_marcha = con.execute(
        "SELECT 1 FROM trabajos WHERE estado IN ('pendiente', 'en_curso') AND error IS NULL AND tipo != 'generar_plano' AND json_extract(carga, '$.prenda_id') = ?", (prenda_id,)).fetchone()
    if en_marcha:
        siguiente = "esperar"
    elif p.fotos_pendientes:
        siguiente = "bajar_fotos"
    else:
        siguiente = "completa" if p.foto_id else "pedir_foto"
    enlace = p.enlace or (zara.enlace_busqueda(p.referencia, p.marca) if p.marca in RECHAZAN and p.referencia else None)
    return ResultadoAlta(p, siguiente, enlace=enlace)


def pedir_plano(ctx: Contexto, prenda_id: int) -> int:
    todas = fotos.de_prenda(ctx.con, prenda_id)
    reales = [f for f in todas if f.procedencia != "ia" and f.clase in ("plano", "puesta")]
    if not reales:
        raise ValueError("Hace falta una foto de la prenda para generar la versión en plano")
    actual = prendas.obtener(ctx.con, prenda_id).foto_id
    base = next((f for f in reales if f.id == actual), reales[-1])
    clave = f"plano:{prenda_id}:{len(todas) - len([f for f in todas if f.procedencia != 'ia'])}"
    trabajo = trabajos.encolar(ctx.con, "generar_plano", {"prenda_id": prenda_id, "foto_id": base.id, "clave": clave}, clave)
    ctx.con.execute("UPDATE trabajos SET estado = 'pendiente', intentos = 0, error = NULL WHERE id = ? AND estado = 'error'", (trabajo,))
    return trabajo


def elegir_foto(con, prenda_id: int, foto_id: int) -> Prenda:
    foto = fotos.obtener(con, foto_id)
    if foto.prenda_id != prenda_id or foto.clase == "etiqueta":
        raise ValueError("Esa foto no sirve como principal de esta prenda")
    with transaccion(con):
        origenes = {**prendas.obtener(con, prenda_id).origenes, "foto_id": "usuario"}
        prendas.anotar(con, prenda_id, {"foto_id": foto_id, "origenes": origenes})
    return prendas.obtener(con, prenda_id)


# --- Piezas -------------------------------------------------------------------

def _borrador(ctx: Contexto, datos: dict, origen) -> Prenda:
    p = prendas.crear(ctx.con, datos, origen)
    return prendas.actualizar(ctx.con, p.id, {"casa": prendas.casa_actual(ctx.con)}, "foto")


def con_enlace(ctx: Contexto, url: str) -> list[Prenda]:
    return [p for p in prendas.buscar(ctx.con, estado=None) if p.enlace == url and p.estado != "archivada"]


def _encolar_referencia(ctx: Contexto, prenda_id: int, ref: Referencia, pista: str | None = None) -> None:
    carga = {"prenda_id": prenda_id, "marca": ref.marca, "ref": ref.ref, "color": ref.color, "pista": pista}
    trabajos.encolar(ctx.con, "alta_mango" if ref.marca == "Mango" else "alta_buscada", carga, f"ref:{prenda_id}:{ref.ref}:{ref.color}")


def _encolar_analisis(ctx: Contexto, prenda_id: int) -> None:
    if foto_id := prendas.obtener(ctx.con, prenda_id).foto_id:
        trabajos.encolar(ctx.con, "analizar_prenda", {"prenda_id": prenda_id, "foto_id": foto_id}, f"analizar:{prenda_id}:{foto_id}")
    if prendas.obtener(ctx.con, prenda_id).estado != "deseada":  # para decidir una compra basta la principal; las demás gastan cupo
        medir_las_demas(ctx, prenda_id)


def medir_las_demas(ctx: Contexto, prenda_id: int) -> None:
    foto_id = prendas.obtener(ctx.con, prenda_id).foto_id
    # Si la principal se analizó antes de guardar el tono de cada foto, solo le falta la medida
    ya = ctx.con.execute("SELECT 1 FROM trabajos WHERE clave = ? AND estado = 'hecho'", (f"analizar:{prenda_id}:{foto_id}",)).fetchone()
    for f in ctx.con.execute("SELECT id FROM fotos WHERE prenda_id = ? AND clase IN ('plano', 'puesta') AND procedencia != 'ia' AND tono_hex IS NULL AND id IS NOT ?", (prenda_id, None if ya else foto_id)).fetchall():
        trabajos.encolar(ctx.con, "medir_foto", {"prenda_id": prenda_id, "foto_id": f["id"]}, f"medir:{f['id']}")


_FIBRAS = {"algodon": "algodón", "lino": "lino", "lana": "lana", "lambswool": "lana", "merino": "lana", "cashmere": "cachemira", "cachemir": "cachemira", "seda": "seda", "viscosa": "viscosa", "liocel": "lyocell", "lyocell": "lyocell",
           "poliester": "poliéster", "poliamida": "nailon", "nailon": "nailon", "nylon": "nailon", "piel": "cuero", "cuero": "cuero"}


def _tejido(composicion: str | None) -> str | None:
    """La fibra con más porcentaje."""
    partes = re.findall(r"(\d{1,3}) ?% ?([^,\d]+)", normal(composicion or ""))
    for _, material in sorted(partes, key=lambda x: -int(x[0]))[:1]:
        return next((t for f, t in _FIBRAS.items() if f in material), None)
    return None


def _aplicar_ficha(ctx: Contexto, prenda_id: int, f: FichaTienda, origen="tienda") -> None:
    prendas.actualizar(ctx.con, prenda_id, {
        "marca": f.marca, "referencia": f.referencia, "codigo_color": f.codigo_color, "nombre": f.nombre, "precio": f.precio, "composicion": f.composicion,
        "enlace": f.enlace, "corte": corte_en_texto(f.nombre) or corte_en_texto(f.descripcion), "tejido": _tejido(f.composicion)}, origen)
    if f.marca in RECHAZAN:  # las baja el navegador del usuario
        prendas.anotar(ctx.con, prenda_id, {"fotos_pendientes": f.fotos[:MAX_FOTOS_TIENDA]})


def _guardar_de_tienda(ctx: Contexto, prenda_id: int, url: str, clase: Clase, contenido: bytes) -> Foto:
    foto = fotos.guardar(ctx.con, contenido, clase, "tienda", prenda_id, clave=f"tienda:{prenda_id}:{url}")
    _elegir_principal(ctx.con, prenda_id)
    if clase in ("plano", "tejido"):
        _medir_tono(ctx, foto)
    return foto


def _elegir_principal(con, prenda_id: int) -> None:
    p = prendas.obtener(con, prenda_id)
    if p.origenes.get("foto_id") == "usuario":
        return
    posibles = [f for f in fotos.de_prenda(con, prenda_id) if f.procedencia != "ia" and f.clase in ("plano", "puesta")]
    mejor = min(posibles, key=lambda f: (f.clase != "plano", f.id), default=None)
    prendas.anotar(con, prenda_id, {"foto_id": mejor and mejor.id})


def _medir_tono(ctx: Contexto, foto: Foto, caja=None, visto: str | None = None) -> None:
    """Mide el color en una foto y rehace el tono de la prenda con lo medido en todas."""
    ctx.con.execute("UPDATE fotos SET tono_hex = ?, visto = ? WHERE id = ?", (tono.medir(foto.ruta, foto.clase, caja, visto), visto, foto.id))
    p = prendas.obtener(ctx.con, foto.prenda_id)
    filas = ctx.con.execute("SELECT * FROM fotos WHERE prenda_id = ? AND tono_hex IS NOT NULL AND procedencia != 'ia' ORDER BY id", (p.id,)).fetchall()
    # La luz de la tienda es más de fiar que la de casa, y la muestra de tejido o la prenda en plano valen por dos puestas
    filas = [f for f in filas if f["procedencia"] == "tienda"] or filas
    votos = [f for f in filas for _ in range(1 if f["clase"] == "puesta" else 2)]
    hexa = tono.combinar([f["tono_hex"] for f in votos])
    vistos = [f["visto"] for f in votos if f["visto"]]
    nombre = tono.nombrar(hexa, max(vistos, key=vistos.count, default=None), vaquero="vaquer" in f"{p.tipo} {p.tejido}")
    prendas.actualizar(ctx.con, p.id, {"tono": nombre, "tono_hex": hexa}, "tienda" if filas[0]["procedencia"] == "tienda" else "foto")


def aplicar_vista(con, prenda_id: int, v: Vista) -> None:
    datos = {c: getattr(v, c) for c in ("tipo", "papel", "corte", "largo", "tejido", "grosor", "estampado", "logo", "formalidad", "temporadas")}
    prendas.actualizar(con, prenda_id, {c: x for c, x in datos.items() if c not in OPCIONES or x}, "foto")


def poner_nombre(con, prenda_id: int) -> None:
    p = prendas.obtener(con, prenda_id)
    if p.tipo and p.origenes.get("nombre", "foto") == "foto":
        prendas.actualizar(con, prenda_id, {"nombre": " ".join(filter(None, (p.tipo.capitalize(), p.corte, p.tono)))}, "foto")


def _avisar(ctx: Contexto, prenda_id: int, aviso: str | None) -> None:
    prendas.anotar(ctx.con, prenda_id, {"aviso": aviso})


# --- Trabajos -----------------------------------------------------------------

def _alta_buscada(ctx: Contexto, c: dict) -> None:
    ficha = ctx.ia.buscar_ficha(Referencia(c["marca"], c["ref"], c["color"]), c["pista"])
    if not ficha:
        return _avisar(ctx, c["prenda_id"], "No he encontrado esta referencia. Sube una captura de la tienda o una foto tuya.")
    with transaccion(ctx.con):
        _aplicar_ficha(ctx, c["prenda_id"], ficha)
        if not ficha.fotos:
            _avisar(ctx, c["prenda_id"], "He encontrado la ficha, pero sin fotos de ese color. Sube una captura o una foto tuya.")
        elif not c["color"] and c["marca"] in INDITEX:
            _avisar(ctx, c["prenda_id"], "No sé de qué color es la tuya: comprueba la foto o escribe la referencia completa, con el color al final.")


def _bajar(ctx: Contexto, prenda_id: int, lista: list) -> None:
    bajadas = 0
    for url, clase in lista:
        try:
            contenido = red.descargar_imagen(url)
            with transaccion(ctx.con):
                _guardar_de_tienda(ctx, prenda_id, url, clase, contenido)
            bajadas += 1
        except (ValueError, httpx.HTTPError) as e:
            log.info("Foto descartada: %s", e)
    if bajadas:
        _encolar_analisis(ctx, prenda_id)
    else:
        _avisar(ctx, prenda_id, "La tienda no me ha dado fotos. Sube una captura o una foto tuya.")


def _alta_mango(ctx: Contexto, c: dict) -> None:
    lista = mango.ficha(c["ref"], c["color"]).fotos
    _bajar(ctx, c["prenda_id"], [f for f in lista if f[1] != "tejido"][:MAX_FOTOS_TIENDA] + [f for f in lista if f[1] == "tejido"])
    trabajos.encolar(ctx.con, "datos_mango", c, f"datos:{c['prenda_id']}")


def _datos_mango(ctx: Contexto, c: dict) -> None:
    if ficha := ctx.ia.buscar_ficha(Referencia("Mango", c["ref"], c["color"])):
        _aplicar_ficha(ctx, c["prenda_id"], ficha)


def _alta_enlace(ctx: Contexto, c: dict) -> None:
    try:
        ficha = pagina.interpretar(pagina.abrir(c["url"], ctx.navegador))
    except TiendaBloquea as e:
        return _avisar(ctx, c["prenda_id"], f"{e}. Sube una captura o una foto tuya.")
    if ficha.marca == "Mango" and ficha.referencia and ficha.codigo_color:
        ficha.fotos = mango.ficha(ficha.referencia, ficha.codigo_color).fotos or ficha.fotos
    ficha.enlace = c["url"]
    _aplicar_ficha(ctx, c["prenda_id"], ficha)
    puestas = [f for f in ficha.fotos if f[1] != "tejido"][:MAX_FOTOS_TIENDA]
    _bajar(ctx, c["prenda_id"], puestas + [f for f in ficha.fotos if f[1] == "tejido"])


def _analizar_prenda(ctx: Contexto, c: dict) -> None:
    foto = fotos.obtener(ctx.con, c["foto_id"])
    vistas = ctx.ia.analizar(fotos.para_ia(foto, ctx.ajustes.tapar_cara), "prenda").vistas
    with transaccion(ctx.con):
        if vistas:
            aplicar_vista(ctx.con, c["prenda_id"], vistas[0])
        _medir_tono(ctx, foto, *((vistas[0].caja, vistas[0].tono) if vistas else ()))
        poner_nombre(ctx.con, c["prenda_id"])


def _analizar_foto(ctx: Contexto, c: dict) -> None:
    pid, modo = c["prenda_id"], c["modo"]
    foto = fotos.obtener(ctx.con, c["foto_id"])
    a = ctx.ia.analizar(fotos.para_ia(foto, ctx.ajustes.tapar_cara), modo)
    ref = leer_referencia(f"{a.marca or ''} {'/'.join(filter(None, (a.referencia, a.codigo_color)))}") or leer_referencia(f"{a.marca or ''} {a.referencia or ''}")
    with transaccion(ctx.con):
        if modo != "prenda":
            datos = {"marca": ref.marca if ref else titulo(a.marca), "referencia": ref.ref if ref else a.referencia, "codigo_color": ref.color if ref else a.codigo_color,
                     "talla": a.talla, "composicion": a.composicion, "tejido": _tejido(a.composicion)}
            if modo == "captura":
                datos |= {"nombre": titulo(a.nombre), "corte": corte_en_texto(a.nombre)}
            prendas.actualizar(ctx.con, pid, datos, "etiqueta" if modo == "etiqueta" else "tienda")
        if modo != "etiqueta":
            if not a.vistas:
                return _avisar(ctx, pid, "La IA no reconoce ninguna prenda en la foto. Puedes rellenar los datos a mano o subir otra.")
            v = a.vistas[0]
            aplicar_vista(ctx.con, pid, v)
            medida, caja = foto, v.caja
            if v.caja:
                medida, caja = fotos.recortar(ctx.con, foto.id, v.caja, pid, clave=f"recorte:{foto.id}"), None
                ctx.con.execute("UPDATE fotos SET prenda_id = NULL WHERE id = ?", (foto.id,))  # la original se conserva, fuera de la ficha
                _elegir_principal(ctx.con, pid)
            _medir_tono(ctx, medida, caja, v.tono)
            poner_nombre(ctx.con, pid)
        if ref and (ref.marca != "Mango" or ref.color) and not prendas.obtener(ctx.con, pid).enlace:
            _encolar_referencia(ctx, pid, ref)


def _medir_foto(ctx: Contexto, c: dict) -> None:
    """Las demás fotos solo afinan el tono; los datos salen de la principal."""
    foto, p = fotos.obtener(ctx.con, c["foto_id"]), prendas.obtener(ctx.con, c["prenda_id"])
    vistas = ctx.ia.analizar(fotos.para_ia(foto, ctx.ajustes.tapar_cara), "prenda").vistas
    # En una foto de cuerpo entero la IA puede fijarse en otra prenda: esa no cuenta
    if vista := next((v for v in vistas if v.papel == p.papel and v.caja), None):
        with transaccion(ctx.con):
            _medir_tono(ctx, foto, vista.caja, vista.tono)


def _mas_fotos(ctx: Contexto, c: dict) -> None:
    p = prendas.obtener(ctx.con, c["prenda_id"])
    tengo = {f["clave"].split(":", 2)[2] for f in ctx.con.execute("SELECT clave FROM fotos WHERE prenda_id = ? AND clave LIKE 'tienda:%'", (p.id,))} | {u for u, _ in p.fotos_pendientes}
    if p.marca == "Mango":
        if not p.codigo_color:
            return
        nuevas = [f for f in mango.ficha(p.referencia, p.codigo_color).fotos if f[0] not in tengo]
        for url, clase in nuevas:
            try:
                contenido = red.descargar_imagen(url)
            except (ValueError, httpx.HTTPError) as e:
                log.info("Foto descartada: %s", e)
                continue
            with transaccion(ctx.con):
                _guardar_de_tienda(ctx, p.id, url, clase, contenido)
    elif ficha := ctx.ia.buscar_ficha(Referencia(p.marca, p.referencia, p.codigo_color), p.nombre):
        nuevas = [list(f) for f in ficha.fotos if f[0] not in tengo]
        prendas.anotar(ctx.con, p.id, {"fotos_pendientes": [*p.fotos_pendientes, *nuevas][:MAX_FOTOS_TIENDA]})
    for f in fotos.de_prenda(ctx.con, p.id):
        if f.clase == "tejido" and not ctx.con.execute("SELECT tono_hex FROM fotos WHERE id = ?", (f.id,)).fetchone()["tono_hex"]:
            _medir_tono(ctx, f)
    _encolar_analisis(ctx, p.id)


def _generar_plano(ctx: Contexto, c: dict) -> None:
    p = prendas.obtener(ctx.con, c["prenda_id"])
    descripcion = ", ".join(filter(None, (p.nombre or p.tipo or "la prenda principal", p.corte and f"corte {p.corte}", p.tono and f"color {p.tono}", p.tejido)))
    base = fotos.obtener(ctx.con, c["foto_id"])
    otras = [f for f in fotos.de_prenda(ctx.con, p.id) if f.id != base.id and f.procedencia == base.procedencia and f.clase in ("plano", "puesta")]
    with tempfile.TemporaryDirectory(prefix="closet-plano-") as tmp:
        salida = Path(tmp, "plano.png")
        ctx.ia.generar_plano([fotos.para_ia(f, ctx.ajustes.tapar_cara) for f in (base, *otras)][:MAX_FOTOS_PLANO], descripcion, salida)
        fotos.guardar(ctx.con, salida.read_bytes(), "plano", "ia", p.id, clave=c["clave"])


MANEJADORES |= {
    "alta_buscada": _alta_buscada, "alta_mango": _alta_mango, "datos_mango": _datos_mango, "alta_enlace": _alta_enlace,
    "bajar_fotos": lambda ctx, c: _bajar(ctx, c["prenda_id"], c["fotos"]),
    "analizar_prenda": _analizar_prenda, "medir_foto": _medir_foto, "mas_fotos": _mas_fotos, "analizar_foto": _analizar_foto, "generar_plano": _generar_plano,
}
