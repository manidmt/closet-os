from datetime import datetime, timedelta

import pytest

from app import db, trabajador, trabajos
from app.ia.base import CupoAgotado
from app.trabajador import Aplazar, procesar_uno

AHORA = datetime(2026, 12, 30, 10, 0)


def fila(con, tid):
    return con.execute("SELECT * FROM trabajos WHERE id = ?", (tid,)).fetchone()


def test_misma_clave_es_el_mismo_trabajo(con):
    assert trabajos.encolar(con, "a", {"x": 1}, "k") == trabajos.encolar(con, "a", {"x": 1}, "k")


def test_reintenta_tres_veces_y_deja_error_visible(ctx, monkeypatch):
    def falla(ctx, carga):
        raise RuntimeError("se cayó")
    monkeypatch.setitem(trabajador.MANEJADORES, "a", falla)
    tid = trabajos.encolar(ctx.con, "a", {}, "k")
    assert procesar_uno(ctx, AHORA)
    assert not procesar_uno(ctx, AHORA + timedelta(seconds=59))
    assert procesar_uno(ctx, AHORA + timedelta(minutes=1))
    assert not procesar_uno(ctx, AHORA + timedelta(minutes=5))
    assert procesar_uno(ctx, AHORA + timedelta(minutes=6))
    f = fila(ctx.con, tid)
    assert (f["estado"], f["intentos"], f["error"]) == ("error", 3, "se cayó")
    assert not procesar_uno(ctx, AHORA + timedelta(days=1))


def test_reintentar_devuelve_un_error_a_la_cola(ctx, monkeypatch):
    monkeypatch.setitem(trabajador.MANEJADORES, "a", lambda ctx, carga: None)
    tid = trabajos.encolar(ctx.con, "a", {}, "k")
    ctx.con.execute("UPDATE trabajos SET estado = 'error', intentos = 3 WHERE id = ?", (tid,))
    trabajos.reintentar(ctx.con, tid)
    assert procesar_uno(ctx, AHORA) and fila(ctx.con, tid)["estado"] == "hecho"


def test_aplazar_no_gasta_intento(ctx, monkeypatch):
    def sin_cupo(ctx, carga):
        raise Aplazar(3600, "Cupo de IA agotado")
    monkeypatch.setitem(trabajador.MANEJADORES, "a", sin_cupo)
    tid = trabajos.encolar(ctx.con, "a", {}, "k")
    procesar_uno(ctx, AHORA)
    f = fila(ctx.con, tid)
    assert (f["estado"], f["intentos"], f["error"]) == ("pendiente", 0, "Cupo de IA agotado")
    assert trabajos.tomar(ctx.con, AHORA + timedelta(minutes=59)) is None
    assert trabajos.tomar(ctx.con, AHORA + timedelta(minutes=60)).id == tid


def test_reinicio_retoma_lo_que_estaba_en_curso(con):
    tid = trabajos.encolar(con, "a", {"x": 1}, "k")
    trabajos.tomar(con, AHORA)
    assert trabajos.tomar(con, AHORA) is None
    assert trabajos.recuperar(con) == 1
    t = trabajos.tomar(con, AHORA)
    assert (t.id, t.carga) == (tid, {"x": 1})


def test_un_trabajo_que_tumba_el_proceso_acaba_en_error(con):
    tid = trabajos.encolar(con, "a", {}, "k")
    for _ in range(3):
        assert trabajos.tomar(con, AHORA)
        trabajos.recuperar(con)
    assert trabajos.tomar(con, AHORA) is None
    assert fila(con, tid)["estado"] == "error"


def test_dos_conexiones_no_toman_el_mismo(con, tmp_path):
    trabajos.encolar(con, "a", {}, "k")
    otra = db.conectar(tmp_path / "data" / "closet.db")
    assert trabajos.tomar(con, AHORA) and trabajos.tomar(otra, AHORA) is None
    otra.close()


def test_tipo_desconocido_es_error_visible(ctx):
    tid = trabajos.encolar(ctx.con, "nada", {}, "k")
    procesar_uno(ctx, AHORA)
    assert "nada" in fila(ctx.con, tid)["error"]


def test_cupo_agotado_aplaza_una_hora(ctx, monkeypatch):
    def sin_cupo(ctx, carga):
        raise CupoAgotado("Cupo de IA agotado")
    monkeypatch.setitem(trabajador.MANEJADORES, "a", sin_cupo)
    tid = trabajos.encolar(ctx.con, "a", {}, "k")
    procesar_uno(ctx, AHORA)
    assert fila(ctx.con, tid)["intentos"] == 0
    assert trabajos.tomar(ctx.con, AHORA + timedelta(minutes=60)).id == tid
