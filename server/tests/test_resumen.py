from datetime import date, timedelta

import pytest

from app import outfits, resumen, tiempo
from app.prendas import crear
from app.vocabulario import TONOS

HOY = date(2026, 12, 30)


def mia(con, tipo, tono="negro", estado="activa", **k):
    return crear(con, {"nombre": f"{tipo} {tono}", "tipo": tipo, "tono": tono, "casa": "Madrid", **k}, "usuario", estado=estado).id


def poner(con, dia, *ids, confirmado=True):
    return outfits.registrar(con, dia, list(ids), confirmado)


def dias(con, n, *ids, hasta=HOY):
    for i in range(n):
        poner(con, hasta - timedelta(days=i), *ids)


def test_sin_nada(con):
    r = resumen.calcular(con, HOY)
    assert (r.primer_dia, r.dias, r.total, r.mas_puestas, r.coste, r.familias) == (None, 0, 0, [], [], [])


def test_con_un_dia_dice_lo_que_es_cierto_y_nada_mas(con):
    a, b, c = mia(con, "jersey"), mia(con, "vaquero", "vaquero claro"), mia(con, "botas", "topo", precio=100)
    poner(con, date(2026, 12, 24), a, b)
    r = resumen.calcular(con, HOY)
    assert (r.primer_dia, r.dias, r.usadas, r.total) == ("2026-12-24", 1, 2, 3)
    assert r.mas_puestas == [] and r.olvidadas is None and r.contraste is None
    assert r.calendario == [resumen.Dia("2026-12-24", [a, b])]
    assert r.coste == [] and r.con_precio_sin_usos == 1


def test_planes_y_dias_por_confirmar_no_cuentan(con):
    a = mia(con, "jersey", precio=10)
    poner(con, date(2026, 12, 20), a, confirmado=False)
    con.execute("INSERT INTO outfits (fecha, estado, procesado) VALUES ('2026-12-21', 'planificado', 1)")
    con.execute("INSERT INTO outfit_prendas VALUES (2, ?, 0)", (a,))
    r = resumen.calcular(con, HOY)
    assert (r.dias, r.usadas, r.primer_dia, r.calendario, r.coste) == (0, 0, None, [], [])


def test_dos_outfits_el_mismo_dia_son_un_dia(con):
    a = mia(con, "jersey")
    dias(con, 3, a)
    poner(con, HOY, a)
    r = resumen.calcular(con, HOY)
    assert r.dias == 3 and r.mas_puestas == [resumen.Uso(a, 3)] and len(r.calendario) == 3


def test_los_usos_de_antes_cuentan_en_el_coste_pero_no_en_el_ano(con):
    botas, jersey = mia(con, "botas", "topo", precio=180), mia(con, "jersey", precio=40)
    con.execute("UPDATE prendas SET usos_previos = 11 WHERE id = ?", (botas,))
    poner(con, HOY, botas)
    r = resumen.calcular(con, HOY)
    assert r.mas_puestas == []
    assert r.coste == [resumen.Coste(botas, 180, 12, 15.0, 11)] and r.con_precio_sin_usos == 1


def test_coste_de_menos_a_mas_y_sin_precio_primero_las_mas_usadas(con):
    cara, barata, sin, sin_usar = mia(con, "abrigo", precio=100), mia(con, "polo", precio=5), mia(con, "jersey"), mia(con, "chino")
    dias(con, 2, cara, barata, sin)
    r = resumen.calcular(con, HOY)
    assert [c.prenda_id for c in r.coste] == [barata, cara] and r.sin_precio == [sin, sin_usar]


def test_olvidadas_solo_con_dias_suficientes_y_de_esta_temporada(con):
    diario, quieto = mia(con, "jersey"), mia(con, "botas")
    bano, nuevo, otra = mia(con, "bañador", temporadas=["verano"]), mia(con, "polo"), mia(con, "gorro", casa="Pueblo")
    con.execute("UPDATE prendas SET creada = '2026-01-01 10:00:00' WHERE id != ?", (nuevo,))
    con.execute("UPDATE prendas SET creada = '2026-12-20 10:00:00' WHERE id = ?", (nuevo,))
    dias(con, 10, diario)
    assert resumen.calcular(con, HOY).olvidadas is None
    poner(con, HOY - timedelta(days=100), quieto)
    dias(con, 40, diario)
    r = resumen.calcular(con, HOY)
    assert [(o.prenda_id, o.ultimo_uso) for o in r.olvidadas] == [(otra, None), (quieto, "2026-09-21")]


def test_familias_con_lo_que_hay_y_lo_que_se_pone(con):
    azules = [mia(con, "polo", "azul marino") for _ in range(3)]
    gris = mia(con, "jersey", "gris medio")
    mia(con, "chino", "caqui", estado="deseada")
    r = resumen.calcular(con, HOY)
    assert [(f.nombre, f.prendas, f.usos) for f in r.familias] == [("Azules", azules, 0), ("Grises", [gris], 0)]
    dias(con, 20, gris)
    r = resumen.calcular(con, HOY)
    assert "gris" in r.contraste and "100 %" in r.contraste and "25 %" in r.contraste


def test_todo_tono_tiene_familia():
    assert {t for t in TONOS if resumen.familia(t, None) == "Otros"} == set()
    assert resumen.familia(None, "#1e2943") == "Azules" and resumen.familia(None, None) == "Otros"


def test_ano_elegido_y_doce_meses(con):
    a, vendida = mia(con, "jersey"), mia(con, "polo", estado="archivada")
    dias(con, 3, vendida, hasta=date(2025, 6, 10))
    dias(con, 5, a)
    r = resumen.calcular(con, HOY)
    assert (r.dias, r.anios, r.primer_dia) == (5, [2026, 2025], "2025-06-08")
    r = resumen.calcular(con, HOY, 2025)
    assert r.dias == 3 and r.mas_puestas == [resumen.Uso(vendida, 3)] and (r.desde, r.hasta) == ("2025-01-01", "2025-12-31")
    assert (r.usadas, r.total) == (0, 1)  # la que ya no está no infla lo usado del armario de hoy


def test_un_solo_ano_no_ofrece_elegir(con, monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: date(2027, 1, 2))
    dias(con, 5, mia(con, "jersey"), hasta=date(2027, 1, 2))
    assert resumen.calcular(con, date(2027, 1, 2)).anios == [] and resumen.calcular(con, date(2027, 1, 2)).dias == 5


def test_no_cuenta_el_futuro(con, monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY + timedelta(days=3))
    poner(con, HOY + timedelta(days=3), mia(con, "jersey"))
    assert resumen.calcular(con, HOY).dias == 0


@pytest.mark.parametrize("anio", [0, -1, 99999])
def test_ano_imposible(con, anio):
    with pytest.raises(ValueError):
        resumen.calcular(con, HOY, anio)
