"""Cola de trabajos en la propia base. El intento se cuenta al tomarlo: así cuentan también las caídas."""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from .db import transaccion

MAX_INTENTOS = 3
ESPERAS = (timedelta(minutes=1), timedelta(minutes=5))


@dataclass
class Trabajo:
    id: int
    tipo: str
    carga: dict
    intentos: int


def encolar(con, tipo: str, carga: dict, clave: str, cuando: datetime | None = None) -> int:
    con.execute("INSERT INTO trabajos (tipo, carga, clave, disponible) VALUES (?, ?, ?, ?) ON CONFLICT(clave) DO NOTHING",
                (tipo, json.dumps(carga, ensure_ascii=False), clave, cuando.isoformat() if cuando else ""))
    return con.execute("SELECT id FROM trabajos WHERE clave = ?", (clave,)).fetchone()["id"]


def programar(con, tipo: str, cuando: datetime) -> int:
    """Uno solo en espera por tipo: si ya lo hay, cambia de hora."""
    with transaccion(con):
        espera = con.execute("SELECT id FROM trabajos WHERE tipo = ? AND estado = 'pendiente'", (tipo,)).fetchone()
        if espera:
            con.execute("UPDATE trabajos SET disponible = ?, intentos = 0, error = NULL WHERE id = ?", (cuando.isoformat(), espera["id"]))
            return espera["id"]
        return con.execute("INSERT INTO trabajos (tipo, carga, clave, disponible) VALUES (?, '{}', ? || ':' || (SELECT IFNULL(MAX(id), 0) + 1 FROM trabajos), ?)",
                           (tipo, tipo, cuando.isoformat())).lastrowid


def tomar(con, ahora: datetime) -> Trabajo | None:
    filas = con.execute(
        """UPDATE trabajos SET estado = 'en_curso', intentos = intentos + 1 WHERE id = (
             SELECT id FROM trabajos WHERE estado = 'pendiente' AND disponible <= ? ORDER BY disponible, id LIMIT 1)
           RETURNING *""", (ahora.isoformat(),)).fetchall()
    return Trabajo(filas[0]["id"], filas[0]["tipo"], json.loads(filas[0]["carga"]), filas[0]["intentos"]) if filas else None


def terminar(con, trabajo_id: int) -> None:
    con.execute("UPDATE trabajos SET estado = 'hecho', error = NULL WHERE id = ?", (trabajo_id,))


def fallar(con, trabajo_id: int, error: str, ahora: datetime) -> None:
    with transaccion(con):
        intentos = con.execute("SELECT intentos FROM trabajos WHERE id = ?", (trabajo_id,)).fetchone()["intentos"]
        if intentos >= MAX_INTENTOS:
            con.execute("UPDATE trabajos SET estado = 'error', error = ? WHERE id = ?", (error, trabajo_id))
        else:
            con.execute("UPDATE trabajos SET estado = 'pendiente', error = ?, disponible = ? WHERE id = ?",
                        (error, (ahora + ESPERAS[intentos - 1]).isoformat(), trabajo_id))


def aplazar(con, trabajo_id: int, hasta: datetime, motivo: str) -> None:
    con.execute("UPDATE trabajos SET estado = 'pendiente', intentos = intentos - 1, error = ?, disponible = ? WHERE id = ?",
                (motivo, hasta.isoformat(), trabajo_id))


def reintentar(con, trabajo_id: int) -> None:
    con.execute("UPDATE trabajos SET estado = 'pendiente', intentos = 0, disponible = '' WHERE id = ? AND estado != 'en_curso'", (trabajo_id,))


def recuperar(con) -> int:
    """Al arrancar: lo que quedó a medias vuelve a la cola, salvo que ya haya agotado los intentos."""
    return con.execute(
        """UPDATE trabajos SET estado = CASE WHEN intentos >= ? THEN 'error' ELSE 'pendiente' END,
             error = 'El proceso se interrumpió a medias' WHERE estado = 'en_curso'""", (MAX_INTENTOS,)).rowcount


def listar(con, estado: str | None = None) -> list[dict]:
    filas = con.execute("SELECT * FROM trabajos WHERE (:e IS NULL AND estado != 'hecho') OR estado = :e ORDER BY id DESC LIMIT 100", {"e": estado})
    return [{**dict(f), "carga": json.loads(f["carga"])} for f in filas]
