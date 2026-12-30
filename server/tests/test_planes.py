"""Lo planificado no cuenta como uso, y un día no se apunta dos veces."""
from datetime import date, timedelta

import pytest

from app import outfits, prendas, sugerencias, tiempo
from app.outfits import Decision

from .conftest import hacer_jpg

HOY = date(2026, 12, 30)
MANANA, AYER = HOY + timedelta(days=1), HOY - timedelta(days=1)


@pytest.fixture(autouse=True)
def es_hoy(monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)


@pytest.fixture
def ropa(con):
    return {n: prendas.crear(con, {"nombre": n, "tipo": t, "casa": "Madrid"}, "usuario", estado="activa").id
            for n, t in (("jersey", "jersey"), ("camiseta", "camiseta"), ("vaquero", "vaquero"), ("chino", "chino"), ("botas", "botas"))}


def look(ropa, *nombres):
    return [ropa[n] for n in nombres]


def dias(con, fecha):
    return [(o.estado, o.prendas) for o in outfits.historial(con, fecha, fecha)]


def test_un_plan_por_dia_y_no_cuenta_como_uso(con, ropa):
    uno, otro = look(ropa, "jersey", "vaquero", "botas"), look(ropa, "camiseta", "chino", "botas")
    a = outfits.planificar(con, MANANA, uno)
    b = outfits.planificar(con, MANANA, otro)
    assert a.id == b.id and dias(con, MANANA) == [("planificado", otro)]
    assert prendas.obtener(con, ropa["botas"]).usos == 0 and prendas.obtener(con, ropa["botas"]).ultimo_uso is None
    assert sugerencias.mirar(con, otro)["puesto"] is None
    outfits.quitar_plan(con, MANANA)
    outfits.quitar_plan(con, MANANA)
    assert dias(con, MANANA) == []


def test_no_se_planifica_el_pasado_ni_lo_ya_apuntado_ni_ropa_que_no_es_suya(con, ropa):
    uno = look(ropa, "jersey", "vaquero", "botas")
    with pytest.raises(ValueError, match="pasado"):
        outfits.planificar(con, AYER, uno)
    prendas.cambiar_estado(con, ropa["jersey"], "deseada")
    with pytest.raises(ValueError, match="jersey"):
        outfits.planificar(con, MANANA, uno)
    outfits.registrar(con, HOY, look(ropa, "camiseta", "chino", "botas"), True)
    with pytest.raises(ValueError, match="apuntado"):
        outfits.planificar(con, HOY, look(ropa, "camiseta", "vaquero", "botas"))


def test_ponerselo_gasta_el_plan(con, ropa):
    uno = look(ropa, "jersey", "vaquero", "botas")
    outfits.planificar(con, HOY, look(ropa, "camiseta", "chino", "botas"))
    outfits.registrar(con, HOY, uno, True)
    assert dias(con, HOY) == [("puesto", uno)]


def test_dos_toques_apuntan_una_vez(con, ropa):
    uno = look(ropa, "jersey", "vaquero", "botas")
    a, b = outfits.registrar(con, HOY, uno, True), outfits.registrar(con, HOY, list(reversed(uno)), True)
    assert a.id == b.id and dias(con, HOY) == [("puesto", uno)]
    outfits.registrar(con, HOY, look(ropa, "camiseta", "chino", "botas"), True)   # cambiarse para cenar sigue valiendo
    assert len(dias(con, HOY)) == 2


def test_lo_de_manana_no_puede_estar_puesto(con, ropa):
    with pytest.raises(ValueError, match="no ha llegado"):
        outfits.registrar(con, MANANA, look(ropa, "jersey", "vaquero", "botas"), True)
    o = outfits.planificar(con, MANANA, look(ropa, "jersey", "vaquero", "botas"))
    with pytest.raises(ValueError, match="no ha llegado"):
        outfits.confirmar(con, o.id, [Decision(prenda_id=ropa["jersey"])])


def test_confirmar_la_foto_gasta_el_plan_y_puede_sustituir_lo_apuntado_por_la_manana(con, ropa):
    uno = look(ropa, "jersey", "vaquero", "botas")
    outfits.planificar(con, HOY, look(ropa, "camiseta", "chino", "botas"))
    manana = outfits.registrar(con, HOY, uno, True)
    foto = outfits.recibir_foto(con, hacer_jpg(), "k", HOY)
    decisiones = [Decision(prenda_id=i) for i in uno]
    outfits.confirmar(con, foto.id, decisiones)
    assert len(dias(con, HOY)) == 2                       # sin decir nada se quedan los dos: puede haberse cambiado
    outfits.confirmar(con, foto.id, decisiones, sustituye=[manana.id])
    assert [o.id for o in outfits.historial(con, HOY, HOY)] == [foto.id]
    assert prendas.obtener(con, ropa["jersey"]).usos == 1


def test_solo_se_sustituye_lo_apuntado_ese_dia_sin_foto(con, ropa):
    uno = look(ropa, "jersey", "vaquero", "botas")
    ayer = outfits.registrar(con, AYER, uno, True)
    con_foto = outfits.recibir_foto(con, hacer_jpg(color="#112233"), "otra", HOY)
    outfits.confirmar(con, con_foto.id, [Decision(prenda_id=uno[0])])
    foto = outfits.recibir_foto(con, hacer_jpg(), "k", HOY)
    outfits.confirmar(con, foto.id, [Decision(prenda_id=i) for i in uno], sustituye=[ayer.id, con_foto.id, foto.id])
    assert len(outfits.historial(con, AYER, HOY)) == 3
