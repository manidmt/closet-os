"""Prendas: alta, edición respetando el origen de cada dato, y búsqueda."""
import json
import re
import sqlite3
from dataclasses import dataclass, field, fields
from datetime import date, datetime, timedelta
from typing import Any, Literal

from . import trabajos
from .db import transaccion
from .vocabulario import OPCIONES, TIPOS, TONOS, normal

Origen = Literal["usuario", "tienda", "etiqueta", "foto"]
FUERZA = {"foto": 0, "etiqueta": 1, "tienda": 2, "usuario": 3}
CALMA = timedelta(minutes=10)  # al meter ropa se suelen meter varias: los outfits se piensan cuando se para
ESTADOS = ("borrador", "activa", "deseada", "archivada")
LISTAS = ("colores_secundarios", "estilos", "temporadas")


@dataclass
class Prenda:
    id: int
    estado: str
    nombre: str | None = None
    tipo: str | None = None
    papel: str | None = None
    marca: str | None = None
    referencia: str | None = None
    codigo_color: str | None = None
    enlace: str | None = None
    talla: str | None = None
    tono: str | None = None
    tono_hex: str | None = None
    colores_secundarios: list[str] = field(default_factory=list)
    estampado: str | None = None
    logo: str | None = None
    corte: str | None = None
    largo: str | None = None
    composicion: str | None = None
    tejido: str | None = None
    grosor: str | None = None
    formalidad: int | None = None
    estilos: list[str] = field(default_factory=list)
    temporadas: list[str] = field(default_factory=list)
    casa: str | None = None
    precio: float | None = None
    fecha_compra: str | None = None
    notas: str | None = None
    origenes: dict[str, str] = field(default_factory=dict)
    foto_id: int | None = None
    fotos_pendientes: list[list[str]] = field(default_factory=list)
    aviso: str | None = None
    vieja_id: str | None = None
    usos: int = 0
    ultimo_uso: str | None = None
    foto_procedencia: str | None = None  # «ia» se dice en la ficha, no encima de la foto
    foto_outfit_id: int | None = None  # la que se usa al combinar: en plano si la hay


_NO_EDITABLES = {"id", "estado", "origenes", "foto_id", "fotos_pendientes", "aviso", "vieja_id", "usos", "ultimo_uso", "foto_procedencia", "foto_outfit_id"}
EDITABLES = [f.name for f in fields(Prenda) if f.name not in _NO_EDITABLES]
_TEXTOS = set(EDITABLES) - {*LISTAS, "precio", "formalidad"}
_JSON = (*LISTAS, "origenes", "fotos_pendientes")

_SELECT = """
SELECT p.*, p.usos_previos + (
    SELECT COUNT(DISTINCT o.fecha) FROM outfit_prendas op JOIN outfits o ON o.id = op.outfit_id
    WHERE op.prenda_id = p.id AND o.estado = 'puesto') AS usos,
  (SELECT MAX(o.fecha) FROM outfit_prendas op JOIN outfits o ON o.id = op.outfit_id
    WHERE op.prenda_id = p.id AND o.estado = 'puesto') AS ultimo_uso,
  (SELECT f.procedencia FROM fotos f WHERE f.id = p.foto_id) AS foto_procedencia,
  COALESCE((SELECT f.id FROM fotos f WHERE f.id = p.foto_id AND f.clase = 'plano'),
    (SELECT MAX(f.id) FROM fotos f WHERE f.prenda_id = p.id AND f.clase = 'plano'), p.foto_id) AS foto_outfit_id
FROM prendas p
"""


def _prenda(fila: sqlite3.Row) -> Prenda:
    datos = {f.name: fila[f.name] for f in fields(Prenda)}
    for c in _JSON:
        datos[c] = json.loads(datos[c])
    return Prenda(**datos)


def validar(con, datos: dict[str, Any]) -> None:
    for campo, valor in datos.items():
        if campo not in EDITABLES:
            raise ValueError(f"{campo}: no es un dato editable")
        if valor is None or valor == []:
            continue
        if campo in LISTAS and not (isinstance(valor, list) and all(isinstance(v, str) for v in valor)):
            raise ValueError(f"{campo}: tiene que ser una lista de textos")
        if campo in _TEXTOS and not isinstance(valor, str):
            raise ValueError(f"{campo}: tiene que ser un texto")
        if campo == "precio" and (isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < 0):
            raise ValueError("precio: tiene que ser un número")
        if campo == "tono_hex" and not re.fullmatch(r"#[0-9a-f]{6}", valor):
            raise ValueError("tono_hex: tiene que ser como #1f2a44")
        if campo == "fecha_compra" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor):
            raise ValueError("fecha_compra: tiene que ser como 2026-12-30")
        if campo in OPCIONES:
            malos = [v for v in (valor if isinstance(valor, list) else [valor]) if v not in OPCIONES[campo]]
            if malos:
                raise ValueError(f"{campo}: «{malos[0]}» no vale. Opciones: {', '.join(OPCIONES[campo])}")
        if campo == "formalidad" and valor not in (1, 2, 3, 4, 5):
            raise ValueError("formalidad: tiene que ir de 1 a 5")
        if campo == "casa" and valor not in casas(con):
            raise ValueError(f"casa: «{valor}» no existe. Opciones: {', '.join(casas(con))}")


def anotar(con, prenda_id: int, datos: dict[str, Any]) -> None:
    """Escribe columnas tal cual, sin mirar orígenes. Para datos internos; los de la prenda van por `actualizar`."""
    if not datos:
        return
    valores = {k: json.dumps(v if v is not None else [], ensure_ascii=False) if k in _JSON else v for k, v in datos.items()}
    con.execute(f"UPDATE prendas SET {', '.join(f'{k} = :{k}' for k in valores)} WHERE id = :_id", {**valores, "_id": prenda_id})


def obtener(con, prenda_id: int) -> Prenda:
    fila = con.execute(_SELECT + " WHERE p.id = ?", (prenda_id,)).fetchone()
    if not fila:
        raise LookupError(f"No existe la prenda {prenda_id}")
    return _prenda(fila)


def crear(con, datos: dict, origen: Origen, estado: str = "borrador") -> Prenda:
    if estado not in ESTADOS:
        raise ValueError(f"estado: opciones {', '.join(ESTADOS)}")
    with transaccion(con):
        validar(con, datos)
        pid = con.execute("INSERT INTO prendas (estado) VALUES (?)", (estado,)).lastrowid
        return actualizar(con, pid, datos, origen)


def actualizar(con, prenda_id: int, cambios: dict, origen: Origen) -> Prenda:
    """Aplica solo los datos cuyo origen actual no es más fiable. Vaciar un dato es cosa del usuario."""
    with transaccion(con):
        validar(con, cambios)
        actual = obtener(con, prenda_id)
        if cambios.get("tipo") and "papel" not in cambios:
            cambios = {**cambios, "papel": TIPOS[cambios["tipo"]]}
        if origen == "usuario" and cambios.get("tono") in TONOS and "tono_hex" not in cambios:
            cambios = {**cambios, "tono_hex": TONOS[cambios["tono"]]}
        origenes, aplicar = dict(actual.origenes), {}
        for campo, valor in cambios.items():
            if valor in (None, [], "") and origen != "usuario":
                continue
            if campo in origenes and FUERZA[origenes[campo]] > FUERZA[origen]:
                continue
            aplicar[campo], origenes[campo] = (None if valor == "" else valor), origen
        anotar(con, prenda_id, {**aplicar, "origenes": origenes})
        return obtener(con, prenda_id)


def cambiar_estado(con, prenda_id: int, estado: str) -> Prenda:
    if estado not in ESTADOS:
        raise ValueError(f"estado: opciones {', '.join(ESTADOS)}")
    antes = obtener(con, prenda_id).estado
    con.execute("UPDATE prendas SET estado = ? WHERE id = ?", (estado, prenda_id))
    if estado == "activa" and antes == "deseada" and not obtener(con, prenda_id).casa:  # hasta ahora no estaba en ninguna
        anotar(con, prenda_id, {"casa": casa_actual(con)})
    if estado == "activa" != antes:
        trabajos.programar(con, "sugerir_outfits", datetime.now() + CALMA)
    return obtener(con, prenda_id)


def buscar(con, *, texto: str | None = None, papel=None, tipo=None, tono=None, corte=None, tejido=None, estilo: str | None = None,
           casa=None, estado: str | None = "activa", sin_usar_desde: date | None = None) -> list[Prenda]:
    igual = {"papel": papel, "tipo": tipo, "tono": tono, "corte": corte, "tejido": tejido, "casa": casa, "estado": estado}
    igual = {k: v for k, v in igual.items() if v}
    donde = " WHERE " + " AND ".join(f"p.{k} = :{k}" for k in igual) if igual else ""
    lista = [_prenda(f) for f in con.execute(_SELECT + donde + " ORDER BY p.id DESC", igual)]
    if estilo:
        lista = [p for p in lista if normal(estilo) in map(normal, p.estilos)]
    if sin_usar_desde:
        lista = [p for p in lista if not p.ultimo_uso or p.ultimo_uso < sin_usar_desde.isoformat()]
    for palabra in normal(texto or "").split():
        lista = [p for p in lista if palabra in normal(" ".join(filter(None, (
            p.nombre, p.marca, p.referencia, p.tipo, p.tono, p.corte, p.tejido, p.composicion, p.notas, *p.estilos))))]
    return lista


def por_referencia(con, marca: str, ref: str, color: str | None) -> list[Prenda]:
    filas = con.execute(
        _SELECT + " WHERE p.marca = :m AND p.referencia = :r AND (:c IS NULL OR p.codigo_color = :c) AND p.estado != 'archivada' ORDER BY p.id",
        {"m": marca, "r": ref, "c": color})
    return [_prenda(f) for f in filas]


def casas(con) -> list[str]:
    return [f["nombre"] for f in con.execute("SELECT nombre FROM casas ORDER BY orden")]


def casa_actual(con) -> str:
    fila = con.execute("SELECT nombre FROM casas ORDER BY actual DESC, orden LIMIT 1").fetchone()
    return fila["nombre"]


def fijar_casa_actual(con, casa: str) -> None:
    if casa not in casas(con):
        raise ValueError(f"casa: «{casa}» no existe")
    con.execute("UPDATE casas SET actual = (nombre = ?)", (casa,))


def guardar_casas(con, pares: list[tuple[str | None, str]]) -> None:
    """Lista completa de casas como (nombre anterior o None, nombre nuevo). Las que falten se borran si están vacías."""
    nuevas = [n.strip() for _, n in pares]
    if not nuevas or not all(nuevas) or len(set(nuevas)) != len(nuevas):
        raise ValueError("casas: hacen falta nombres distintos y no vacíos")
    with transaccion(con):
        siguen = {a for a, _ in pares if a}
        for casa in casas(con):
            if casa not in siguen:
                if con.execute("SELECT 1 FROM prendas WHERE casa = ?", (casa,)).fetchone():
                    raise ValueError(f"casas: {casa} todavía tiene prendas")
                con.execute("DELETE FROM casas WHERE nombre = ?", (casa,))
        # Nombres provisionales para poder intercambiar dos casas
        for i, (anterior, _) in enumerate(pares):
            if anterior:
                con.execute("UPDATE casas SET nombre = ? WHERE nombre = ?", (f"\0{i}", anterior))
        for i, ((anterior, _), nueva) in enumerate(zip(pares, nuevas)):
            if anterior:
                con.execute("UPDATE casas SET nombre = ?, orden = ? WHERE nombre = ?", (nueva, i, f"\0{i}"))
            else:
                con.execute("INSERT INTO casas VALUES (?, ?, 0)", (nueva, i))
