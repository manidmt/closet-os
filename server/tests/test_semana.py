from datetime import date, datetime, timedelta

import pytest

from app import maleta, outfits, prendas, semana, sugerencias, tiempo

from .conftest import hacer_jpg
from .test_tiempo import Red, respuesta
from .test_vestir import meter

HOY = date(2026, 12, 30)
AHORA = datetime(2026, 12, 30, 8)
UN_DIA = timedelta(days=1)


@pytest.fixture(autouse=True)
def red(monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)
    r = Red(respuesta(maxima=9, minima=3))
    monkeypatch.setattr(tiempo, "_pedir", r)
    return r


@pytest.fixture
def ropa(con):
    return meter(con)


def con_tiempo(con, red, ahora=AHORA, **t):
    red.cuerpo = respuesta(**t)
    con.execute("DELETE FROM previsiones")
    assert semana.actualizar_tiempo(con, HOY, ahora)


def ver(con, hoy=HOY, ahora=AHORA):
    return semana.ver(con, hoy, ahora)


def looks(s):
    return [d["prendas"] for d in s["dias"]]


def test_siete_dias_seguidos_aunque_cambie_el_ano(con, ropa):
    s = ver(con)
    assert [d["fecha"] for d in s["dias"]] == [date(2026, 12, 30), date(2026, 12, 31)] + [date(2027, 1, n) for n in range(1, 6)]
    assert {d["estado"] for d in s["dias"]} == {"propuesta"} and all(len(d["prendas"]) >= 3 for d in s["dias"])
    assert con.execute("SELECT COUNT(*) FROM outfits").fetchone()[0] == 0


def test_abrir_no_toca_la_red_y_dice_si_hay_que_pedir_el_tiempo(con, red, ropa):
    s = ver(con)
    assert red.pedidas == [] and s["tiempo"] == {"estado": "pendiente", "pedir": True} and s["dias"][0]["tiempo"] is None
    semana.actualizar_tiempo(con, HOY, AHORA)
    s = ver(con)
    assert s["tiempo"] == {"estado": "bien", "pedir": False}
    assert s["dias"][0]["tiempo"] == {"maxima": 9, "minima": 3, "cielo": "nubes", "prob": 0, "llueve": False}


def test_sin_red_hay_semana_y_lo_dice(con, red, ropa):
    import httpx
    red.error = httpx.ConnectError("sin red")
    assert semana.actualizar_tiempo(con, HOY, AHORA) is False
    s = ver(con)
    assert s["tiempo"] == {"estado": "fallo", "pedir": False} and all(d["prendas"] for d in s["dias"])


def test_sin_ciudad_la_pide_y_sigue_habiendo_semana(con, red, ropa):
    prendas.fijar_casa_actual(con, "Pueblo")
    meter(con, casa="Pueblo")
    s = ver(con)
    assert s["tiempo"] == {"estado": "sin_ciudad", "pedir": False} and s["casa"] == "Pueblo" and s["ciudad"] is None
    assert semana.actualizar_tiempo(con, HOY, AHORA) is False and red.pedidas == []
    assert all(d["prendas"] for d in s["dias"])


def test_recargar_no_la_cambia_ni_tampoco_apuntar_votar_o_que_pase_un_dia(con, red, ropa):
    con_tiempo(con, red)
    antes = looks(ver(con))
    assert looks(ver(con)) == antes
    con_tiempo(con, red, maxima=10, minima=4)
    assert looks(ver(con)) == antes
    sugerencias.valorar(con, [ropa["jersey gris"], ropa["vaquero"], ropa["deportivas"]], "gusta")
    outfits.registrar(con, HOY, antes[0], True)
    assert looks(ver(con)) == antes
    assert looks(ver(con, HOY + UN_DIA, AHORA + UN_DIA))[:6] == antes[1:]


def test_se_rehace_solo_lo_que_deja_de_valer(con, red, ropa):
    con_tiempo(con, red)
    antes = looks(ver(con))
    con_ante = [i for i, l in enumerate(antes) if ropa["botas de ante"] in l]
    assert con_ante
    con_tiempo(con, red, maxima=9, minima=3, mm=0.8, prob=30, codigo=61)
    luego = looks(ver(con))
    assert not any(ropa["botas de ante"] in l for l in luego)
    assert luego[: con_ante[0]] == antes[: con_ante[0]]


def test_cuando_llega_el_tiempo_se_piensa_con_el(con, red, ropa):
    ver(con)
    con_tiempo(con, red, maxima=30, minima=22, codigo=0)
    abrigos = {ropa[n] for n in ("plumífero", "borreguito", "parka")}
    assert not any(abrigos & set(l) for l in looks(ver(con)))


def test_lo_que_ya_no_esta_o_no_convence_se_cambia(con, ropa):
    primero = looks(ver(con))[0]
    sugerencias.valorar(con, primero, "no")
    segundo = looks(ver(con))[0]
    assert segundo != primero
    prendas.cambiar_estado(con, segundo[0], "archivada")
    assert segundo[0] not in {i for l in looks(ver(con)) for i in l}


def test_un_plan_manda_y_lo_de_al_lado_no_lo_repite(con, ropa):
    plan = [ropa["jersey azul"], ropa["negro"], ropa["deportivas"], ropa["plumífero"]]
    outfits.planificar(con, HOY + 2 * UN_DIA, plan)
    dias = ver(con)["dias"]
    assert (dias[2]["estado"], dias[2]["prendas"]) == ("plan", plan)
    for vecino in (dias[1], dias[3]):
        assert not {ropa["jersey azul"], ropa["negro"]} & set(vecino["prendas"])


def test_un_plan_avisa_si_llueve_o_si_algo_ya_no_esta_aqui(con, red, ropa):
    outfits.planificar(con, HOY + UN_DIA, [ropa["jersey azul"], ropa["negro"], ropa["botas de ante"], ropa["plumífero"]])
    assert ver(con)["dias"][1]["avisos"] == []
    con_tiempo(con, red, maxima=9, minima=3, mm=9, prob=90, codigo=63)
    prendas.actualizar(con, ropa["negro"], {"casa": "Playa"}, "usuario")
    assert ver(con)["dias"][1]["avisos"] == ["negro no está en Madrid", "Puede llover y es de ante: botas de ante"]


def test_hoy_ya_puesto_o_con_la_foto_por_confirmar(con, ropa):
    lo = looks(ver(con))[0]
    foto = outfits.recibir_foto(con, hacer_jpg(), "k", HOY)
    assert ver(con)["dias"][0] | {"tiempo": None} == ver(con)["dias"][0]
    assert (ver(con)["dias"][0]["estado"], ver(con)["dias"][0]["outfit_id"]) == ("por_confirmar", foto.id)
    puesto = outfits.registrar(con, HOY, lo, True)
    hoy = ver(con)["dias"][0]
    assert (hoy["estado"], hoy["outfit_id"], hoy["prendas"]) == ("puesto", puesto.id, lo)


def test_lo_planificado_que_no_se_confirmo_se_pregunta_unos_dias(con, ropa, monkeypatch):
    uno, otro = [ropa["jersey azul"], ropa["negro"], ropa["deportivas"]], [ropa["jersey gris"], ropa["vaquero"], ropa["deportivas"]]
    outfits.planificar(con, HOY, uno)
    outfits.planificar(con, HOY + UN_DIA, otro)
    assert ver(con)["sin_confirmar"] == []
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY + 2 * UN_DIA)
    assert ver(con, HOY + 2 * UN_DIA)["sin_confirmar"] == [{"fecha": HOY + UN_DIA, "prendas": otro}, {"fecha": HOY, "prendas": uno}]
    outfits.registrar(con, HOY + UN_DIA, otro, True)
    assert [d["fecha"] for d in ver(con, HOY + 2 * UN_DIA)["sin_confirmar"]] == [HOY]
    assert ver(con, HOY + 9 * UN_DIA)["sin_confirmar"] == []


def test_armario_vacio_dice_lo_que_falta(con):
    s = ver(con)
    assert s["falta"] == ["arriba", "abajo", "calzado"] and [d["estado"] for d in s["dias"]] == ["nada"] * 7 and s["viaje"] is None


def test_otro_para_un_dia_respeta_lo_fijo_y_lo_visto(con, red, ropa):
    con_tiempo(con, red, maxima=9, minima=3, mm=9, prob=90, codigo=63)
    manana = HOY + UN_DIA
    vistos = [ver(con)["dias"][1]["prendas"]]
    for _ in range(4):
        s = semana.otro(con, manana, [ropa["negro"]], vistos, HOY, AHORA)
        assert ropa["negro"] in s.prendas and ropa["botas de ante"] not in s.prendas and s.prendas not in vistos
        vistos.append(s.prendas)


# --- Con un viaje por medio ---

@pytest.fixture
def viaje(con, red, ropa):
    tiempo.poner_ciudad(con, "Pueblo", "Segovia", 37.19, -3.61)
    return semana.hacer_maleta(con, HOY + 2 * UN_DIA, HOY + 4 * UN_DIA, HOY, AHORA, casa="Pueblo")


def test_los_dias_de_viaje_salen_de_la_maleta_y_del_tiempo_de_alli(con, red, ropa, viaje):
    s = ver(con)
    assert [d["ciudad"] for d in s["dias"]] == ["Madrid"] * 2 + ["Segovia"] * 3 + ["Madrid"] * 2
    for d in s["dias"][2:5]:
        assert set(d["prendas"]) <= set(viaje.prendas)
    semana.actualizar_tiempo(con, HOY, AHORA)
    assert {p["latitude"] for _, p in red.pedidas} == {"40.42", "37.19"}
    assert (s["viaje"]["nombre"], s["viaje"]["estado"], s["viaje"]["total"], s["viaje"]["dentro"]) == ("Pueblo", "preparando", len(viaje.prendas), 0)


def test_la_maleta_ensena_los_mismos_outfits_que_la_semana(con, ropa, viaje):
    m = semana.ver_maleta(con, HOY, AHORA)
    assert [d["prendas"] for d in m["dias"]] == looks(ver(con))[2:5]
    assert m["outfits"] >= 3 and m["alli"] == [] and m["prendas"] == viaje.prendas
    assert looks(ver(con))[2:5] == [d["prendas"] for d in semana.ver_maleta(con, HOY, AHORA)["dias"]]


def test_cambiar_la_maleta_recalcula_sus_outfits(con, ropa, viaje):
    fuera = semana.ver_maleta(con, HOY, AHORA)["dias"][0]["prendas"][1]
    maleta.editar(con, viaje.id, quitar=[fuera])
    assert fuera not in {i for d in semana.ver_maleta(con, HOY, AHORA)["dias"] for i in d["prendas"]}


def test_alli_y_a_la_vuelta(con, ropa, viaje):
    maleta.llegar(con, viaje.id, viaje.prendas)
    ida = viaje.ida
    s = ver(con, ida, AHORA + 2 * UN_DIA)
    assert [d["ciudad"] for d in s["dias"]] == ["Segovia"] * 3 + ["Madrid"] * 4 and all(d["prendas"] for d in s["dias"])
    assert len({i for d in s["dias"][3:] for i in d["prendas"]} - set(viaje.prendas)) > 0      # a la vuelta está todo
    tarde = ver(con, viaje.vuelta + 2 * UN_DIA, AHORA + 6 * UN_DIA)                            # se ha alargado: sigue allí hasta que diga que vuelve
    assert {d["ciudad"] for d in tarde["dias"]} == {"Segovia"}


def test_un_viaje_que_no_se_llego_a_hacer_no_estorba(con, ropa, viaje):
    assert {d["ciudad"] for d in ver(con, viaje.vuelta + UN_DIA, AHORA + 5 * UN_DIA)["dias"]} == {"Madrid"}


def test_viaje_a_otra_ciudad(con, red, ropa):
    v = semana.hacer_maleta(con, HOY + UN_DIA, HOY + 2 * UN_DIA, HOY, AHORA, ciudad=tiempo.Lugar("Roma", 41.89, 12.48))
    maleta.llegar(con, v.id, v.prendas)
    d = ver(con, HOY + UN_DIA)["dias"][0]
    assert d["ciudad"] == "Roma" and set(d["prendas"]) <= set(v.prendas)


def test_hacer_la_maleta_pide_antes_el_tiempo_de_alli_y_sin_red_tambien_sale(con, red, ropa):
    import httpx
    tiempo.poner_ciudad(con, "Pueblo", "Segovia", 37.19, -3.61)
    red.error = httpx.ReadTimeout("lenta")
    assert semana.hacer_maleta(con, HOY, HOY + UN_DIA, HOY, AHORA, casa="Pueblo").prendas
    assert len(red.pedidas) == 1


def test_con_todo_justo_y_pegas_tampoco_cambia_al_recargar(con, red):
    meter(con, "jersey azul", "jersey gris", "negro", "botas de ante", "borreguito")
    con_tiempo(con, red, maxima=9, minima=3, mm=9, prob=90, codigo=63)
    antes = ver(con)
    assert all(d["avisos"] for d in antes["dias"]) and looks(ver(con)) == looks(antes)
    meter(con, "deportivas", "parka", "vaquero")
    assert not any(d["avisos"] for d in ver(con)["dias"][:2])          # ha llegado ropa: se vuelve a pensar
