"""Las prendas del antiguo diario de Notion: solo se ofrecen como equivalentes para heredar usos y casa."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import prendas
from .db import transaccion
from .prendas import Prenda
from .vocabulario import normal


@dataclass
class PrendaVieja:
    id: str
    nombre: str
    papel: str | None
    casa: str | None
    usos: int


def cargar(con, ruta: Path) -> int:
    filas = json.loads(ruta.read_text())
    with transaccion(con):
        con.executemany(
            """INSERT INTO prendas_viejas (id, nombre, papel, casa, usos) VALUES (:id, :nombre, :papel, :casa, :usos)
               ON CONFLICT(id) DO UPDATE SET nombre = excluded.nombre, papel = excluded.papel, casa = excluded.casa, usos = excluded.usos""", filas)
    return len(filas)


def _palabras(texto: str) -> set[str]:
    separado = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", texto)
    # Sin plural ni género: «Blancas» y «blanca» son la misma palabra
    return {re.sub(r"(?<=\w{3})[oae]?s?$", "", p) for p in re.findall(r"[a-zñ]{3,}", normal(separado))}


def equivalentes(con, prenda: Prenda, max: int = 3) -> list[PrendaVieja]:
    mias = _palabras(" ".join(filter(None, (prenda.nombre, prenda.marca, prenda.tono, prenda.tipo))))
    libres = con.execute(
        "SELECT id, nombre, papel, casa, usos FROM prendas_viejas WHERE papel = ? AND id NOT IN (SELECT vieja_id FROM prendas WHERE vieja_id IS NOT NULL AND id != ?)",
        (prenda.papel, prenda.id))
    puntuadas = [(len(mias & _palabras(v.nombre)), v) for v in (PrendaVieja(**dict(f)) for f in libres)]
    return [v for puntos, v in sorted(puntuadas, key=lambda x: (-x[0], -x[1].usos)) if puntos][:max]


def heredar(con, prenda_id: int, vieja_id: str) -> Prenda:
    with transaccion(con):
        vieja = con.execute("SELECT * FROM prendas_viejas WHERE id = ?", (vieja_id,)).fetchone()
        if not vieja:
            raise LookupError(f"No existe la prenda antigua {vieja_id}")
        if con.execute("SELECT 1 FROM prendas WHERE vieja_id = ? AND id != ?", (vieja_id, prenda_id)).fetchone():
            raise ValueError(f"{vieja['nombre']} ya está asignada a otra prenda")
        prendas.anotar(con, prenda_id, {"vieja_id": vieja_id, "usos_previos": vieja["usos"]})
        if vieja["casa"] in prendas.casas(con):
            prendas.actualizar(con, prenda_id, {"casa": vieja["casa"]}, "usuario")
    return prendas.obtener(con, prenda_id)
