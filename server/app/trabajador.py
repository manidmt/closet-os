"""Proceso que saca trabajos de la cola, de uno en uno."""
import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable

from . import trabajos

log = logging.getLogger("closet.trabajador")
PAUSA = 2


@dataclass
class Contexto:
    con: sqlite3.Connection
    ajustes: Any
    ia: Any
    navegador: Any = None


class Aplazar(Exception):
    """No es un fallo: hay que volver a intentarlo más tarde sin gastar intento."""

    def __init__(self, segundos: int, motivo: str):
        super().__init__(motivo)
        self.segundos, self.motivo = segundos, motivo


MANEJADORES: dict[str, Callable[[Contexto, dict], None]] = {}


def procesar_uno(ctx: Contexto, ahora: datetime) -> bool:
    trabajo = trabajos.tomar(ctx.con, ahora)
    if not trabajo:
        return False
    try:
        if trabajo.tipo not in MANEJADORES:
            raise RuntimeError(f"Tipo de trabajo desconocido: {trabajo.tipo}")
        MANEJADORES[trabajo.tipo](ctx, trabajo.carga)
    except Aplazar as e:
        trabajos.aplazar(ctx.con, trabajo.id, ahora + timedelta(seconds=e.segundos), e.motivo)
    except Exception as e:
        log.exception("Falló %s %s", trabajo.tipo, trabajo.id)
        trabajos.fallar(ctx.con, trabajo.id, str(e) or type(e).__name__, ahora)
    else:
        trabajos.terminar(ctx.con, trabajo.id)
    return True


def bucle(ctx: Contexto) -> None:
    trabajos.recuperar(ctx.con)
    while True:
        if not procesar_uno(ctx, datetime.now()):
            time.sleep(PAUSA)
