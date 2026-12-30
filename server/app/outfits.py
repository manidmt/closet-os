"""Lo que me pongo cada día: de la foto a la confirmación."""
import json
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Iterable, Literal

from . import fotos, prendas, tiempo, tono, trabajos
from .altas import aplicar_vista, poner_nombre
from .db import transaccion
from .emparejar import candidatas
from .ia.base import Vista
from .trabajador import MANEJADORES, Contexto

ANTIGUEDAD = timedelta(days=60)  # una foto más vieja o del futuro no dice cuándo me lo puse
_DEBAJO = {"camiseta", "camiseta de tirantes", "camisa", "polo"}


@dataclass
class Deteccion:
    id: int
    vista: dict
    candidatas: list[int]
    propuesta_id: int | None
    otro_color_de: int | None
    marcada: bool


@dataclass
class Outfit:
    id: int
    fecha: date
    estado: str
    foto_id: int | None
    procesado: bool
    ocasion: str | None
    nota: str | None
    aviso: str | None = None
    prendas: list[int] = field(default_factory=list)
    detecciones: list[Deteccion] = field(default_factory=list)


@dataclass
class Decision:
    deteccion_id: int | None = None
    accion: Literal["mia", "nueva", "saltar"] = "mia"
    prenda_id: int | None = None


def obtener(con, outfit_id: int) -> Outfit:
    f = con.execute("SELECT * FROM outfits WHERE id = ?", (outfit_id,)).fetchone()
    if not f:
        raise LookupError(f"No existe el día {outfit_id}")
    trabajo = con.execute("SELECT error FROM trabajos WHERE clave = ? AND estado != 'hecho'", (f"dia:{outfit_id}",)).fetchone()
    detecciones = [
        Deteccion(d["id"], json.loads(d["vista"]), json.loads(d["candidatas"]), d["propuesta_id"], d["otro_color_de"], bool(d["marcada"]))
        for d in con.execute("SELECT * FROM detecciones WHERE outfit_id = ? ORDER BY orden", (outfit_id,))]
    return Outfit(f["id"], date.fromisoformat(f["fecha"]), f["estado"], f["foto_id"], bool(f["procesado"]), f["ocasion"], f["nota"], trabajo and trabajo["error"],
                  [p["prenda_id"] for p in con.execute("SELECT prenda_id FROM outfit_prendas WHERE outfit_id = ? ORDER BY orden", (outfit_id,))], detecciones)


def historial(con, desde: date, hasta: date) -> list[Outfit]:
    filas = con.execute("SELECT id FROM outfits WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC, id DESC", (desde.isoformat(), hasta.isoformat())).fetchall()
    return [obtener(con, f["id"]) for f in filas]


def recibir_foto(con, contenido: bytes, clave: str, hoy: date) -> Outfit:
    hecha = fotos.fecha(contenido)
    dia = hecha if hecha and hoy - ANTIGUEDAD <= hecha <= hoy else hoy
    with transaccion(con):
        foto = fotos.guardar(con, contenido, "dia", "mia", clave=clave)
        con.execute("INSERT INTO outfits (fecha, estado, foto_id) VALUES (?, 'por_confirmar', ?) ON CONFLICT(foto_id) DO NOTHING", (dia.isoformat(), foto.id))
        outfit_id = con.execute("SELECT id FROM outfits WHERE foto_id = ?", (foto.id,)).fetchone()["id"]
        trabajos.encolar(con, "foto_dia", {"outfit_id": outfit_id}, f"dia:{outfit_id}")
    return obtener(con, outfit_id)


def registrar(con, fecha: date, prenda_ids: list[int], confirmado: bool) -> Outfit:
    """Apunta un día sin foto. Repetir lo mismo no lo apunta dos veces."""
    if confirmado:
        _ha_llegado(fecha)
    with transaccion(con):
        if confirmado:
            for o in historial(con, fecha, fecha):
                if o.estado == "puesto" and set(o.prendas) == set(prenda_ids):
                    return o
            quitar_plan(con, fecha)
        oid = con.execute("INSERT INTO outfits (fecha, estado, procesado) VALUES (?, 'por_confirmar', 1)", (fecha.isoformat(),)).lastrowid
        _poner_prendas(con, oid, prenda_ids)
        if confirmado:
            con.execute("UPDATE outfits SET estado = 'puesto' WHERE id = ?", (oid,))
    return obtener(con, oid)


def _ha_llegado(fecha: date) -> None:
    if fecha > tiempo.hoy():
        raise ValueError("Ese día no ha llegado todavía: se puede planificar, pero no apuntar como puesto")


def planificar(con, fecha: date, prenda_ids: list[int]) -> Outfit:
    """Deja decidido un día que está por venir. Hay un plan por día y no cuenta como uso."""
    if fecha < tiempo.hoy():
        raise ValueError("Ese día ya ha pasado")
    with transaccion(con):
        if con.execute("SELECT 1 FROM outfits WHERE fecha = ? AND estado = 'puesto'", (fecha.isoformat(),)).fetchone():
            raise ValueError("Ese día ya está apuntado")
        for pid in prenda_ids:
            if (p := prendas.obtener(con, pid)).estado != "activa":
                raise ValueError(f"{p.nombre or 'Esa prenda'} no está en tu armario")
        plan = con.execute("SELECT id FROM outfits WHERE fecha = ? AND estado = 'planificado'", (fecha.isoformat(),)).fetchone()
        oid = plan["id"] if plan else con.execute("INSERT INTO outfits (fecha, estado, procesado) VALUES (?, 'planificado', 1)", (fecha.isoformat(),)).lastrowid
        _poner_prendas(con, oid, prenda_ids)
    return obtener(con, oid)


def quitar_plan(con, fecha: date) -> None:
    con.execute("DELETE FROM outfits WHERE fecha = ? AND estado = 'planificado'", (fecha.isoformat(),))


def borrar(con, outfit_id: int) -> None:
    with transaccion(con):
        foto_id = obtener(con, outfit_id).foto_id
        con.execute("DELETE FROM outfits WHERE id = ?", (outfit_id,))
        con.execute("DELETE FROM trabajos WHERE clave = ? AND estado != 'en_curso'", (f"dia:{outfit_id}",))
        if foto_id:
            fotos.borrar(con, foto_id)


def _poner_prendas(con, outfit_id: int, ids: list[int]) -> None:
    ids = list(dict.fromkeys(ids))
    if not ids:
        raise ValueError("No has elegido ninguna prenda")
    for pid in ids:
        if (p := prendas.obtener(con, pid)).estado == "deseada":
            raise ValueError(f"Todavía no tienes «{p.nombre or 'esa prenda'}»: cuando la compres, márcala como comprada")
    con.execute("DELETE FROM outfit_prendas WHERE outfit_id = ?", (outfit_id,))
    con.executemany("INSERT INTO outfit_prendas VALUES (?, ?, ?)", [(outfit_id, pid, i) for i, pid in enumerate(ids)])


def confirmar(con, outfit_id: int, decisiones: list[Decision], fecha: date | None = None, ocasion: str | None = None, nota: str | None = None, sustituye: Iterable[int] = ()) -> Outfit:
    """Fija lo que llevaba. Se puede repetir para corregir. sustituye: lo apuntado ese día sin foto que esto reemplaza."""
    with transaccion(con):
        o = obtener(con, outfit_id)
        _ha_llegado(fecha or o.fecha)
        elegidas = []
        for d in decisiones:
            fila = None
            if d.deteccion_id is not None:
                fila = con.execute("SELECT * FROM detecciones WHERE id = ? AND outfit_id = ?", (d.deteccion_id, outfit_id)).fetchone()
                if not fila:
                    raise LookupError(f"Esa detección no es de este día: {d.deteccion_id}")
            if d.accion == "mia":
                if d.prenda_id is None:
                    raise ValueError("Falta decir qué prenda es")
                elegidas.append(d.prenda_id)
            elif d.accion == "nueva":
                if not fila:
                    raise ValueError("Una prenda nueva tiene que salir de la foto")
                elegidas.append(fila["creada_id"] or _borrador(con, o, fila))
        _poner_prendas(con, outfit_id, elegidas)
        con.execute("UPDATE outfits SET estado = 'puesto', fecha = ?, ocasion = ?, nota = ? WHERE id = ?",
                    ((fecha or o.fecha).isoformat(), ocasion if ocasion is not None else o.ocasion, nota if nota is not None else o.nota, outfit_id))
        dia = fecha or o.fecha
        quitar_plan(con, dia)
        con.executemany("DELETE FROM outfits WHERE id = ? AND id != ? AND fecha = ? AND estado = 'puesto' AND foto_id IS NULL", [(i, outfit_id, dia.isoformat()) for i in sustituye])
    return obtener(con, outfit_id)


def _borrador(con, o: Outfit, deteccion) -> int:
    vista = Vista(**json.loads(deteccion["vista"]))
    p = prendas.crear(con, {"tono": vista.tono or None, "tono_hex": deteccion["tono_hex"], "casa": prendas.casa_actual(con)}, "foto")
    aplicar_vista(con, p.id, vista)
    poner_nombre(con, p.id)
    if vista.caja and o.foto_id:
        foto = fotos.recortar(con, o.foto_id, vista.caja, p.id, clave=f"deteccion:{deteccion['id']}")
        prendas.anotar(con, p.id, {"foto_id": foto.id})
    con.execute("UPDATE detecciones SET creada_id = ? WHERE id = ?", (p.id, deteccion["id"]))
    return p.id


def _con_lo_de_debajo(vistas: list[Vista]) -> list[Vista]:
    """Bajo un jersey o una chaqueta suele haber algo: si no se ve, se pregunta."""
    encima = any(v.tipo in ("jersey", "sudadera") or v.papel == "capa" for v in vistas)
    if encima and not any(v.tipo in _DEBAJO for v in vistas):
        return [*vistas, Vista(tipo="camiseta", papel="arriba", tono="", visibilidad="tapada")]
    return vistas


def procesar(ctx: Contexto, outfit_id: int) -> None:
    con = ctx.con
    if not con.execute("SELECT 1 FROM outfits WHERE id = ? AND estado = 'por_confirmar' AND procesado = 0", (outfit_id,)).fetchone():
        return
    foto = fotos.obtener(con, obtener(con, outfit_id).foto_id)
    enviada = fotos.para_ia(foto, ctx.ajustes.tapar_cara)
    pendientes = "SELECT * FROM detecciones WHERE outfit_id = ? ORDER BY orden"
    if not con.execute(pendientes, (outfit_id,)).fetchone():
        vistas = _con_lo_de_debajo(ctx.ia.analizar(enviada, "dia").vistas)
        with transaccion(con):
            for i, v in enumerate(vistas):
                hexa = tono.medir(foto.ruta, "dia", v.caja) if v.caja else None
                con.execute("INSERT OR IGNORE INTO detecciones (outfit_id, orden, vista, tono_hex) VALUES (?, ?, ?, ?)",
                            (outfit_id, i, json.dumps(asdict(v), ensure_ascii=False), hexa))
    casa = prendas.casa_actual(con)
    for d in con.execute(pendientes, (outfit_id,)).fetchall():
        if not d["resuelta"]:
            _resolver(ctx, d, enviada, casa)
    with transaccion(con):
        # Cada prenda se lleva una vez: se queda en la detección donde más encaja y deja de ofrecerse en las demás
        detecciones = con.execute(pendientes, (outfit_id,)).fetchall()
        duena: dict[int, int] = {}
        for d in sorted((d for d in detecciones if d["propuesta_id"]), key=lambda d: -(d["confianza"] or 0)):
            duena.setdefault(d["propuesta_id"], d["id"])
        for d in detecciones:
            propuesta = d["propuesta_id"] if duena.get(d["propuesta_id"]) == d["id"] else None
            ids = [i for i in json.loads(d["candidatas"]) if duena.get(i, d["id"]) == d["id"]]
            con.execute("UPDATE detecciones SET propuesta_id = ?, candidatas = ?, marcada = ? WHERE id = ?",
                        (propuesta, json.dumps(ids), bool(ctx.ajustes.automarcar and propuesta), d["id"]))
        con.execute("UPDATE outfits SET procesado = 1 WHERE id = ?", (outfit_id,))


def _resolver(ctx: Contexto, d, enviada, casa: str) -> None:
    datos = json.loads(d["vista"])
    vista = Vista(**{**datos, "caja": tuple(datos["caja"]) if datos["caja"] else None})
    posibles = candidatas(ctx.con, vista, d["tono_hex"], casa)
    ids, propuesta, otro_color, confianza = [p.id for p in posibles], None, None, None
    con_foto = [(p.id, fotos.para_ia(fotos.obtener(ctx.con, p.foto_id), ctx.ajustes.tapar_cara)) for p in posibles if p.foto_id]
    if vista.visibilidad != "tapada" and con_foto:
        v = ctx.ia.emparejar(enviada, vista, con_foto)
        propuesta, otro_color, confianza = v.prenda_id, v.otro_color_de, v.confianza
        primero = [propuesta] if propuesta else []
        ids = list(dict.fromkeys([*primero, *v.orden, *ids]))
    ctx.con.execute("UPDATE detecciones SET candidatas = ?, propuesta_id = ?, otro_color_de = ?, confianza = ?, resuelta = 1 WHERE id = ?",
                    (json.dumps(ids), propuesta, otro_color, confianza, d["id"]))


MANEJADORES["foto_dia"] = lambda ctx, c: procesar(ctx, c["outfit_id"])
