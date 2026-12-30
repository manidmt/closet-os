from datetime import date, timedelta

import pytest

from app import maleta, outfits, prendas, sugerencias, tiempo
from app.tiempo import DiaTiempo, Lugar

from .test_vestir import FRIO, LLUVIA, meter

HOY, IDA, VUELTA = date(2026, 12, 30), date(2027, 1, 2), date(2027, 1, 6)
ROMA = Lugar("Roma", 41.89, 12.48)


@pytest.fixture(autouse=True)
def es_hoy(monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)


@pytest.fixture
def ropa(con):
    return meter(con)


def dias(t=None):
    return {IDA + timedelta(days=n): t for n in range((VUELTA - IDA).days + 1)}


def papeles(con, ids):
    r = [prendas.obtener(con, i).papel for i in ids]
    return {p: r.count(p) for p in set(r)}


def test_cinco_dias_con_pocas_prendas_y_varios_outfits(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    hay = papeles(con, v.prendas)
    assert (v.casa, v.desde, v.estado, v.nombre) == ("Pueblo", "Madrid", "preparando", "Pueblo")
    assert len(v.prendas) <= 9 and hay["abajo"] == 2 and hay["arriba"] in (3, 4) and hay["calzado"] <= 2 and 1 <= hay["capa"] <= 2
    assert maleta.cuantos_outfits(con, v) >= 5


def test_si_llueve_en_el_destino_nada_de_ante(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(LLUVIA))
    assert ropa["botas de ante"] not in v.prendas and {ropa["plumífero"], ropa["parka"]} & set(v.prendas)


def test_lo_que_ya_hay_alli_no_se_mete(con, ropa):
    alli = meter(con, "negro", "vaquero", "deportivas", "plumífero", casa="Pueblo")
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    assert not set(v.prendas) & set(alli.values()) and papeles(con, v.prendas).keys() <= {"arriba", "calzado"}
    assert {p.id for p in maleta.alli(con, v)} == set(alli.values())


def test_entra_lo_que_ya_estaba_planificado_para_esos_dias(con, ropa):
    plan = [ropa["blanca"], ropa["corto"], ropa["botas de ante"], ropa["borreguito"]]
    outfits.planificar(con, IDA, plan)
    assert set(plan) <= set(maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO)).prendas)


def test_un_dia_y_un_mes(con, ropa):
    assert len(maleta.crear(con, IDA, IDA, casa="Pueblo", tiempos=dias(FRIO)).prendas) == 4
    maleta.borrar(con, maleta.vivo(con).id)
    largo = maleta.crear(con, IDA, IDA + timedelta(days=29), casa="Pueblo")
    assert len(largo.prendas) <= len(ropa) and papeles(con, largo.prendas)["abajo"] <= 3


def test_quitar_cambiar_y_anadir(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    fuera, otra = v.prendas[0], next(i for i in ropa.values() if i not in v.prendas)
    v = maleta.editar(con, v.id, quitar=[fuera], poner=[otra])
    assert fuera not in v.prendas and otra in v.prendas
    maleta.marcar(con, v.id, otra, True)
    v = maleta.editar(con, v.id, poner=[otra])
    assert v.marcadas == [otra]
    with pytest.raises(LookupError):
        maleta.editar(con, v.id, poner=[999])
    with pytest.raises(LookupError):
        maleta.marcar(con, v.id, fuera, True)


def test_solo_se_mete_ropa_que_tiene_y_no_esta_alli(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    deseada = prendas.crear(con, {"nombre": "Abrigo soñado", "tipo": "abrigo", "casa": "Madrid"}, "usuario", estado="deseada").id
    alli = meter(con, "sudadera", casa="Pueblo")["sudadera"]
    for pid in (deseada, alli):
        with pytest.raises(ValueError):
            maleta.editar(con, v.id, poner=[pid])


def test_ya_estoy_alli_mueve_lo_que_llevo_y_vuelvo_lo_deshace(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    llevo, olvidada = v.prendas[1:], v.prendas[0]
    v = maleta.llegar(con, v.id, llevo)
    casa_de = lambda i: prendas.obtener(con, i).casa
    assert v.estado == "alli" and v.prendas == llevo and prendas.casa_actual(con) == "Pueblo"
    assert {casa_de(i) for i in llevo} == {"Pueblo"} and casa_de(olvidada) == "Madrid"
    assert maleta.llegar(con, v.id, llevo).estado == "alli"           # dos toques
    prendas.actualizar(con, llevo[1], {"casa": "Playa"}, "usuario")  # movida a mano: no se toca
    maleta.volver(con, v.id, [llevo[0]])
    assert [casa_de(llevo[0]), casa_de(llevo[1]), casa_de(llevo[2])] == ["Pueblo", "Playa", "Madrid"]
    assert prendas.casa_actual(con) == "Madrid" and maleta.vivo(con) is None
    maleta.volver(con, v.id, [])                                      # dos toques
    assert casa_de(llevo[0]) == "Pueblo"


def test_a_otra_ciudad_no_se_mueve_ropa(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, ciudad=ROMA, tiempos=dias(FRIO))
    assert (v.casa, v.nombre, v.lugar) == (None, "Roma", ROMA) and maleta.alli(con, v) == []
    maleta.llegar(con, v.id, v.prendas)
    assert prendas.casa_actual(con) == "Madrid" and {p.casa for p in prendas.buscar(con)} == {"Madrid"}
    maleta.volver(con, v.id, [])
    assert maleta.vivo(con) is None


def test_llegar_solo_admite_lo_de_la_lista(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    otra = next(i for i in ropa.values() if i not in v.prendas)
    with pytest.raises(ValueError):
        maleta.llegar(con, v.id, [otra])
    assert maleta.vivo(con).estado == "preparando"


@pytest.mark.parametrize("d, mensaje", [
    (dict(casa="Madrid"), "Ya estás"), (dict(casa="Luna"), "no existe"), (dict(), "dónde"), (dict(casa="Pueblo", ciudad=ROMA), "dónde"),
    (dict(casa="Pueblo", ida=VUELTA, vuelta=IDA), "vuelta"), (dict(casa="Pueblo", ida=HOY - timedelta(days=9), vuelta=HOY - timedelta(days=5)), "pasado"),
    (dict(casa="Pueblo", vuelta=IDA + timedelta(days=31)), "días")])
def test_viajes_que_no_valen(con, ropa, d, mensaje):
    d = {"ida": IDA, "vuelta": VUELTA, **d}
    with pytest.raises(ValueError, match=mensaje):
        maleta.crear(con, d.pop("ida"), d.pop("vuelta"), **d)
    assert maleta.vivo(con) is None


def test_solo_un_viaje_a_la_vez(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo")
    with pytest.raises(ValueError, match="Pueblo"):
        maleta.crear(con, IDA, VUELTA, casa="Playa")
    maleta.llegar(con, v.id, v.prendas)
    with pytest.raises(ValueError, match="allí"):
        maleta.borrar(con, v.id)


def test_con_el_armario_casi_vacio_mete_lo_que_hay(con):
    ids = meter(con, "jersey azul", "negro")
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    assert set(v.prendas) == set(ids.values()) and maleta.cuantos_outfits(con, v) == 0


def test_lo_que_se_archiva_sale_de_la_maleta(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(FRIO))
    prendas.cambiar_estado(con, v.prendas[0], "archivada")
    assert maleta.vivo(con).prendas == v.prendas[1:]


def test_la_prevision_de_una_casa_es_la_de_su_ciudad(con, ropa):
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo")
    assert v.lugar is None
    tiempo.poner_ciudad(con, "Pueblo", "Segovia", 37.19, -3.61)
    assert maleta.vivo(con).lugar.nombre == "Segovia"


def test_el_abrigo_se_elige_para_todo_el_viaje_no_para_el_primer_dia(con):
    meter(con, "jersey azul", "jersey gris", "sudadera", "negro", "vaquero", "deportivas", "parka")
    prendas.crear(con, {"nombre": "Cortavientos", "tipo": "cazadora", "grosor": "fino", "tono_hex": "#1e2943", "casa": "Madrid"}, "usuario", estado="activa")
    t = dias(LLUVIA) | {IDA: DiaTiempo(17, 11, 14.0, "lluvia", 90, 5)}   # el primero, suave; el resto, frío
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=t)
    assert [p.nombre for i in v.prendas if (p := prendas.obtener(con, i)).papel == "capa"] == ["parka"]


def test_dias_suaves_con_noches_heladas_llevan_abrigo_de_verdad(con):
    """Segovia en enero: mirando solo la media del día, la maleta salía sin abrigo o con el cortavientos."""
    meter(con, "negro", "vaquero", "deportivas", "plumífero")
    for nombre, tipo, grosor, tono in (("Gordo azul", "jersey", "grueso", "#283247"), ("Gordo gris", "jersey", "grueso", "#a3a5a8"), ("Gordo crudo", "jersey", "grueso", "#ddd5c5"), ("Cortavientos", "cazadora", "fino", "#a02c2c")):
        prendas.crear(con, {"nombre": nombre, "tipo": tipo, "grosor": grosor, "tono_hex": tono, "casa": "Madrid"}, "usuario", estado="activa")
    suave, helada = DiaTiempo(17, 7, 11.5, "sol", 0, 0), DiaTiempo(17, -1, 8.2, "sol", 0, 0)
    v = maleta.crear(con, IDA, VUELTA, casa="Pueblo", tiempos=dias(suave) | {VUELTA: helada, VUELTA - timedelta(days=1): helada})
    assert [p.nombre for i in v.prendas if (p := prendas.obtener(con, i)).papel == "capa"] == ["plumífero"]


def test_elegir_no_deja_la_base_cogida(con, ropa, monkeypatch):
    """Vestir un viaje largo tarda: mientras, el trabajador tiene que poder escribir."""
    visto = []
    de_verdad = maleta._elegir
    monkeypatch.setattr(maleta, "_elegir", lambda c, *a: visto.append(c.in_transaction) or de_verdad(c, *a))
    maleta.crear(con, IDA, VUELTA, casa="Pueblo")
    assert visto == [False]
