"""Outfits sugeridos: los piensa la IA de fondo, los filtra el sentido común y los puntúa el usuario."""
import random
import tempfile
from dataclasses import dataclass
from datetime import date, datetime
from itertools import product
from pathlib import Path
from typing import Iterable, Iterator, Literal

from PIL import Image, ImageDraw

from . import fotos, trabajos
from .db import transaccion
from .estilo import avisos
from .prendas import Prenda, buscar, casa_actual, obtener
from .trabajador import MANEJADORES, Contexto

TRABAJO = "sugerir_outfits"
ORDEN = ("capa", "arriba", "abajo", "calzado", "accesorio")
OBLIGATORIOS = ("arriba", "abajo", "calzado")
Valor = Literal["gusta", "no"]
# Lo de otoño se sigue llevando en invierno, y el entretiempo es el mismo en primavera y en otoño
_VALE = {"invierno": {"invierno", "otoño"}, "otoño": {"otoño", "primavera"}, "primavera": {"primavera", "otoño"}, "verano": {"verano"}}


@dataclass
class Sugerencia:
    prendas: list[int]
    titulo: str | None = None
    motivo: str | None = None
    ocasion: str | None = None
    origen: Literal["ia", "mia", "reglas"] = "ia"
    valor: Valor | None = None
    de_temporada: bool = True


def clave_de(ids) -> str:
    return ",".join(map(str, sorted(set(ids))))


def ids_de(clave: str) -> list[int]:
    return [int(i) for i in clave.split(",")]


def colocadas(prendas: list[Prenda]) -> list[Prenda]:
    return sorted(prendas, key=lambda p: (ORDEN.index(p.papel) if p.papel in ORDEN else 9, p.id))


def disponibles(con) -> dict[int, Prenda]:
    return {p.id: p for p in buscar(con, casa=casa_actual(con)) if p.papel in ORDEN}


def _falta(prendas) -> list[str]:
    hay = {p.papel for p in prendas}
    return [p for p in OBLIGATORIOS if p not in hay]


def completo(prendas: list[Prenda]) -> bool:
    papeles = [p.papel for p in prendas]
    return all(papeles.count(p) == 1 for p in OBLIGATORIOS) and papeles.count("capa") <= 1


def estacion(dia: date) -> str:
    return ("invierno", "primavera", "verano", "otoño")[dia.month % 12 // 3]


def de_temporada(prendas: list[Prenda], hoy: date) -> bool:
    return all(not p.temporadas or _VALE[estacion(hoy)] & set(p.temporadas) for p in prendas)


def combinaciones(prendas: Iterable[Prenda], fijas: Iterable[Prenda] = ()) -> Iterator[list[Prenda]]:
    """Todos los outfits completos que salen de esas prendas, con y sin capa, sin mirar si pegan (para eso, `avisos`)."""
    prendas, puestas = list(prendas), {p.papel: p for p in fijas}
    zonas = [[puestas[z]] if z in puestas else [p for p in prendas if p.papel == z] for z in OBLIGATORIOS]
    capas = [puestas["capa"]] if "capa" in puestas else [None, *(p for p in prendas if p.papel == "capa")]
    for c in product(capas, *zonas):
        yield [p for p in c if p]


# --- Pensar -------------------------------------------------------------------

def programar(con, ahora: datetime) -> int:
    if falta := _falta(disponibles(con).values()):
        raise ValueError(f"Para combinar te falta ropa de: {', '.join(falta)}")
    return trabajos.programar(con, TRABAJO, ahora)


def estado(con) -> dict:
    f = con.execute("SELECT * FROM trabajos WHERE tipo = ? ORDER BY id DESC LIMIT 1", (TRABAJO,)).fetchone()
    en_marcha = bool(f) and (f["estado"] == "en_curso" or f["estado"] == "pendiente" and not f["error"] and f["disponible"] <= datetime.now().isoformat())
    return {"pensando": en_marcha, "aviso": f["error"] if f and not en_marcha and f["estado"] != "hecho" else None}


def _describir(p: Prenda) -> str:
    datos = (p.tipo, p.nombre, p.tono, p.tono_hex, p.corte and f"corte {p.corte}", p.tejido, p.grosor, p.estampado, p.logo and f"logo {p.logo}",
             p.formalidad and f"formalidad {p.formalidad} de 5", "/".join(p.temporadas))
    return f"- {p.id} [{p.papel}]: {', '.join(str(d) for d in datos if d)}"


def _hoja(con, prendas: list[Prenda], destino: Path) -> None:
    """Todas las prendas en una sola imagen, con su número."""
    ancho, lado = 6, 200
    im = Image.new("RGB", (ancho * lado, (len(prendas) + ancho - 1) // ancho * (lado + 24)), "white")
    dibujo = ImageDraw.Draw(im)
    for i, p in enumerate(prendas):
        x, y = i % ancho * lado, i // ancho * (lado + 24)
        dibujo.text((x + 6, y + 4), str(p.id), fill="black", font_size=18)
        if p.foto_outfit_id:
            with Image.open(fotos.recorte(fotos.obtener(con, p.foto_outfit_id))) as foto:
                foto = foto.convert("RGBA")
                foto.thumbnail((lado - 12, lado - 12))
                im.paste(foto, (x + 6, y + 26), foto)
    im.save(destino, "JPEG", quality=88)


def pensar(ctx: Contexto) -> None:
    con = ctx.con
    mias = disponibles(con)
    if _falta(mias.values()):
        return
    ajenas = {p.id for p in buscar(con, estado="deseada")}  # se puede votar un outfit con algo que aún no tiene: a la IA no le sirve
    votadas = {v: [ids for ids in (ids_de(f["clave"]) for f in con.execute("SELECT clave FROM sugerencias WHERE valor = ? ORDER BY creada DESC LIMIT 40", (v,))) if not ajenas & set(ids)] for v in ("no", "gusta")}
    prendas = [p for p in colocadas(list(mias.values())) if p.papel != "accesorio"]
    with tempfile.TemporaryDirectory(prefix="closet-outfits-") as tmp:
        hoja = Path(tmp, "armario.jpg")
        _hoja(con, prendas, hoja)
        propuestas = ctx.ia.combinar([_describir(p) for p in prendas], hoja, votadas["no"], votadas["gusta"])
    buenas = {}
    for o in propuestas:
        elegidas = [mias[i] for i in set(o.prendas) if i in mias]
        if len(elegidas) == len(o.prendas) and completo(elegidas) and not any(a.grave for a in avisos(elegidas)):
            buenas.setdefault(clave_de(o.prendas), o)
    if not buenas:
        return
    with transaccion(con):
        con.execute("DELETE FROM sugerencias WHERE valor IS NULL")
        con.executemany("INSERT INTO sugerencias (clave, titulo, motivo, ocasion) VALUES (?, ?, ?, ?) ON CONFLICT(clave) DO NOTHING",
                        [(c, o.titulo, o.motivo, o.ocasion) for c, o in buenas.items()])


def proponer(con, ids: list[int], titulo: str, motivo: str) -> None:
    prendas = [obtener(con, i) for i in dict.fromkeys(ids)]
    if any(p.estado == "deseada" for p in prendas):
        raise ValueError("Ese outfit lleva una prenda que todavía no tiene")
    if not completo(prendas):
        raise ValueError("Un outfit lleva un arriba, un abajo, un calzado y, como mucho, una capa")
    if graves := [a.texto for a in avisos(prendas) if a.grave]:
        raise ValueError(graves[0])
    con.execute("INSERT INTO sugerencias (clave, titulo, motivo) VALUES (?, ?, ?) ON CONFLICT(clave) DO UPDATE SET titulo = excluded.titulo, motivo = excluded.motivo", (clave_de(ids), titulo, motivo))


MANEJADORES[TRABAJO] = lambda ctx, _: pensar(ctx)


# --- Usar ---------------------------------------------------------------------

def listar(con, hoy: date) -> list[Sugerencia]:
    """Las que se pueden llevar hoy: con ropa que sigue en el armario y está en esta casa. Primero las de temporada."""
    mias, r = disponibles(con), []
    for f in con.execute("SELECT * FROM sugerencias WHERE valor IS NOT 'no' ORDER BY rowid"):
        prendas = [mias.get(i) for i in ids_de(f["clave"])]
        if all(prendas):
            prendas = colocadas(prendas)
            r.append(Sugerencia([p.id for p in prendas], f["titulo"], f["motivo"], f["ocasion"], f["origen"], f["valor"], de_temporada(prendas, hoy)))
    return sorted(r, key=lambda s: not s.de_temporada)


def valorar(con, ids: list[int], valor: Valor | None) -> None:
    if valor not in ("gusta", "no", None):
        raise ValueError("valor: gusta, no o nada")
    if not ids:
        raise ValueError("No has elegido ninguna prenda")
    for i in ids:
        obtener(con, i)
    with transaccion(con):
        con.execute("INSERT INTO sugerencias (clave, origen, valor) VALUES (?, 'mia', ?) ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor", (clave_de(ids), valor))
        con.execute("DELETE FROM sugerencias WHERE origen = 'mia' AND valor IS NULL")


def otro(con, fijas: list[int], vistos: list[list[int]], hoy: date) -> Sugerencia | None:
    """El siguiente outfit: uno pensado que lleve lo fijado y, si no quedan, uno cualquiera que cumpla las reglas."""
    ya = {clave_de(v) for v in vistos}
    for s in listar(con, hoy):
        if set(fijas) <= set(s.prendas) and clave_de(s.prendas) not in ya:
            return s
    mias = disponibles(con)
    ya |= {f["clave"] for f in con.execute("SELECT clave FROM sugerencias WHERE valor = 'no'")}
    todas = list(combinaciones(mias.values(), [mias.get(i) or obtener(con, i) for i in fijas]))  # lo fijado puede ser una deseada o algo de otra casa
    random.shuffle(todas)
    fuera_de_temporada = None
    for prendas in todas:
        if clave_de(p.id for p in prendas) in ya or avisos(prendas):
            continue
        s = Sugerencia([p.id for p in colocadas(prendas)], origen="reglas", de_temporada=de_temporada(prendas, hoy))
        if s.de_temporada:
            return s
        fuera_de_temporada = fuera_de_temporada or s
    return fuera_de_temporada


def mirar(con, ids: list[int]) -> dict:
    """Lo que hay que saber de un outfit que se está probando."""
    clave = clave_de(ids)
    f = con.execute("SELECT * FROM sugerencias WHERE clave = ?", (clave,)).fetchone()
    dias = con.execute("""SELECT o.fecha, GROUP_CONCAT(op.prenda_id) AS ids FROM outfits o JOIN outfit_prendas op ON op.outfit_id = o.id
                          WHERE o.estado = 'puesto' GROUP BY o.id ORDER BY o.fecha DESC""")
    puesto = next((d["fecha"] for d in dias if set(ids) <= set(ids_de(d["ids"]))), None)  # puede llevar además algo debajo
    return {"avisos": avisos([obtener(con, i) for i in ids]), "puesto": puesto, **{c: f[c] if f else None for c in ("titulo", "motivo", "ocasion", "valor")}}
