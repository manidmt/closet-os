from datetime import date, timedelta

import pytest

from app import estilo, prendas, sugerencias, vestir
from app.sugerencias import clave_de
from app.tiempo import DiaTiempo

HOY = date(2026, 12, 30)
FRIO = DiaTiempo(9, 2, 4.0, "nubes", 0, 0)
FRESCO = DiaTiempo(17, 9, 14.0, "sol", 0, 0)
CALOR = DiaTiempo(33, 20, 29.0, "sol", 0, 0)
LLUVIA = DiaTiempo(12, 7, 8.0, "lluvia", 90, 12)

FRIAS, TODO = ["primavera", "otoño", "invierno"], ["primavera", "verano", "otoño", "invierno"]
ROPA = {  # nombre: tipo, y lo que haga falta
    "jersey azul": ("jersey", dict(tono_hex="#283247", grosor="medio", tejido="lana", temporadas=FRIAS)),
    "jersey gris": ("jersey", dict(tono_hex="#a3a5a8", grosor="medio", tejido="lana", temporadas=FRIAS)),
    "sudadera": ("sudadera", dict(tono_hex="#ddd5c5", grosor="medio", temporadas=FRIAS)),
    "blanca": ("camiseta", dict(tono_hex="#f8f9fa", grosor="medio", temporadas=["primavera", "verano", "otoño"])),
    "marino": ("camiseta", dict(tono_hex="#1e2943", grosor="fino", temporadas=["primavera", "verano"])),
    "negro": ("pantalón", dict(tono_hex="#1e1e20", grosor="medio", temporadas=FRIAS)),
    "vaquero": ("vaquero", dict(tono_hex="#33455b")),
    "corto": ("pantalón corto", dict(tono_hex="#d6c3a3", grosor="fino", temporadas=["verano"])),
    "botas de ante": ("botas", dict(tono_hex="#857a6e", tejido="ante", temporadas=FRIAS)),
    "deportivas": ("zapatillas", dict(tono_hex="#f8f9fa", tejido="cuero", temporadas=TODO)),
    "plumífero": ("plumífero", dict(tono_hex="#b3a996", grosor="grueso", tejido="poliéster", temporadas=["invierno"])),
    "parka": ("gabardina", dict(tono_hex="#65432b", grosor="medio", temporadas=["primavera", "otoño"])),
    "borreguito": ("cazadora", dict(tono_hex="#ddd5c5", grosor="grueso", tejido="poliéster", temporadas=["otoño", "invierno"])),
}


def meter(con, *nombres, casa="Madrid"):
    return {n: prendas.crear(con, {"nombre": n, "tipo": ROPA[n][0], "casa": casa, **ROPA[n][1]}, "usuario", estado="activa").id for n in nombres or ROPA}


@pytest.fixture
def ropa(con):
    return meter(con)


def dia(con, tiempo=None, fecha=HOY):
    return vestir.Dia(fecha, tiempo, sugerencias.disponibles(con))


def nombres(con, eleccion):
    return {prendas.obtener(con, i).nombre for i in eleccion.prendas}


def semana(con, tiempo, dias=7, usados=None):
    v, usados, r = vestir.Vestidor(con), dict(usados or {}), []
    for n in range(dias):
        e = v.elegir(dia(con, tiempo, HOY + timedelta(days=n)), usados)
        usados[HOY + timedelta(days=n)] = [e.prendas]
        r.append(e)
    return r


def test_con_frio_abrigo_y_con_calor_nada_de_lana(con, ropa):
    v = vestir.Vestidor(con)
    helado = nombres(con, v.elegir(dia(con, FRIO), {}))
    assert helado & {"plumífero", "borreguito"} and helado & {"jersey azul", "jersey gris", "sudadera"}
    verano = v.elegir(dia(con, CALOR, date(2026, 7, 15)), {})
    assert nombres(con, verano) <= {"blanca", "marino", "vaquero", "corto", "deportivas"} and not verano.pegas


def test_a_medio_tiempo_ni_plumifero_ni_en_camiseta_a_pelo(con, ropa):
    llevado = [prendas.obtener(con, i) for i in vestir.Vestidor(con).elegir(dia(con, FRESCO), {}).prendas]
    assert "plumífero" not in {p.nombre for p in llevado}
    assert any(p.tipo in ("jersey", "sudadera") or p.papel == "capa" for p in llevado)


def test_si_llueve_nada_de_ante_y_mejor_lo_que_aguanta_el_agua(con, ropa):
    for e in semana(con, LLUVIA):
        assert "botas de ante" not in nombres(con, e) and nombres(con, e) & {"plumífero", "parka"}


def test_si_solo_hay_ante_lo_dice(con):
    meter(con, "jersey azul", "negro", "botas de ante", "parka")
    e = vestir.Vestidor(con).elegir(dia(con, LLUVIA), {})
    assert "botas de ante" in nombres(con, e) and e.pegas == {"ante"}


def test_ante_es_el_tejido_no_un_trozo_de_palabra(con):
    ids = [prendas.crear(con, {"nombre": n, "tipo": "mocasines", "tejido": t}, "usuario").id for n, t in (("Mocasines de antifaz", "cuero"), ("Botas de ante", None), ("Botas", "ante"))]
    assert [vestir.de_ante(prendas.obtener(con, i)) for i in ids] == [False, True, True]


def test_no_repite_outfit_ni_pantalon_ni_arriba_dos_dias_seguidos(con, ropa):
    dias = semana(con, FRIO)
    assert not any(e.pegas for e in dias)
    assert len({clave_de(e.prendas) for e in dias}) == 7
    for a, b in zip(dias, dias[1:]):
        comunes = {prendas.obtener(con, i).papel for i in set(a.prendas) & set(b.prendas)}
        assert not comunes & {"arriba", "abajo"}


def test_con_un_solo_pantalon_repite_y_lo_dice(con):
    meter(con, "jersey azul", "jersey gris", "sudadera", "negro", "deportivas", "plumífero")
    dias = semana(con, FRIO, 3)
    assert [e.pegas for e in dias] == [set(), {"repite_abajo"}, {"repite_abajo"}]


def test_mira_lo_puesto_hace_poco_y_lo_ya_planificado(con, ropa):
    ayer, manana = HOY - timedelta(days=1), HOY + timedelta(days=1)
    usados = {ayer: [[ropa["jersey azul"], ropa["negro"], ropa["deportivas"]]], manana: [[ropa["jersey gris"], ropa["vaquero"], ropa["deportivas"]]]}
    e = vestir.Vestidor(con).elegir(dia(con, FRIO), usados)
    assert nombres(con, e) & {"sudadera", "blanca"} and {"repite_abajo"} == e.pegas


def test_prefiere_lo_que_gusta_y_nunca_lo_que_no(con, ropa):
    gusta = [ropa["jersey gris"], ropa["vaquero"], ropa["deportivas"], ropa["plumífero"]]
    sugerencias.valorar(con, gusta, "gusta")
    assert set(vestir.Vestidor(con).elegir(dia(con, FRIO), {}).prendas) == set(gusta)
    sugerencias.valorar(con, gusta, "no")
    assert set(vestir.Vestidor(con).elegir(dia(con, FRIO), {}).prendas) != set(gusta)


def test_a_un_sugerido_sin_abrigo_se_lo_pone_si_hace_frio(con, ropa):
    sugerencias.proponer(con, [ropa["jersey gris"], ropa["vaquero"], ropa["deportivas"]], "Gris", "Porque sí")
    e = vestir.Vestidor(con).elegir(dia(con, FRIO), {})
    assert {"jersey gris", "vaquero", "deportivas"} < nombres(con, e) and len(e.prendas) == 4


def test_es_estable(con, ropa):
    assert [e.prendas for e in semana(con, FRIO)] == [e.prendas for e in semana(con, FRIO)]


def test_sin_tiempo_se_guia_por_la_epoca(con, ropa):
    v = vestir.Vestidor(con)
    assert nombres(con, v.elegir(dia(con), {})) & {"plumífero", "borreguito", "parka"}
    assert not nombres(con, v.elegir(dia(con, fecha=date(2026, 8, 3)), {})) & {"plumífero", "borreguito", "parka", "jersey azul", "jersey gris"}


def test_si_falta_una_zona_o_nada_pega_no_inventa(con):
    meter(con, "jersey azul", "negro")
    assert vestir.Vestidor(con).elegir(dia(con, FRIO), {}) is None
    chandal = prendas.crear(con, {"nombre": "Pista", "tipo": "zapatillas", "casa": "Madrid", "formalidad": 1}, "usuario", estado="activa")
    for p in sugerencias.disponibles(con).values():
        if p.id != chandal.id:
            prendas.actualizar(con, p.id, {"formalidad": 5}, "usuario")
    assert vestir.Vestidor(con).elegir(dia(con, FRIO), {}) is None


def test_con_doscientas_prendas_no_se_eterniza(con):
    import time
    for i in range(200):
        n = list(ROPA)[i % len(ROPA)]
        prendas.crear(con, {"nombre": f"{n} {i}", "tipo": ROPA[n][0], "casa": "Madrid", **ROPA[n][1]}, "usuario", estado="activa")
    empieza = time.process_time()
    semana(con, FRIO)
    assert time.process_time() - empieza < 3


def test_juzgar_un_outfit_suelto(con, ropa):
    v = vestir.Vestidor(con)
    finito = [ropa["marino"], ropa["corto"], ropa["botas de ante"]]
    assert {"ante", "frio", "lluvia"} <= v.juzgar(finito, dia(con, LLUVIA), {})
    assert "calor" in v.juzgar([ropa["jersey azul"], ropa["negro"], ropa["deportivas"], ropa["plumífero"]], dia(con, CALOR, date(2026, 7, 15)), {})


GOTAS = DiaTiempo(10, 5, 5.5, "lluvia", 28, 1.4)


def test_con_cuatro_gotas_tampoco_ante_y_mejor_lo_que_aguanta(con, ropa):
    dias = semana(con, GOTAS)
    assert not any({"botas de ante", "borreguito"} & nombres(con, e) for e in dias)


def test_cuatro_gotas_no_son_una_pega_si_no_hay_impermeable(con):
    meter(con, "jersey azul", "negro", "deportivas", "borreguito")
    assert vestir.Vestidor(con).elegir(dia(con, GOTAS), {}).pegas == set()


def test_con_frio_mejor_jersey_que_camiseta_bajo_el_abrigo(con):
    meter(con, "jersey azul", "blanca", "negro", "deportivas", "plumífero")
    diez = DiaTiempo(13, 9, 9.5, "nubes", 0, 0)
    assert "jersey azul" in nombres(con, vestir.Vestidor(con).elegir(dia(con, diez), {}))



def test_cuantos_outfits_salen_cuenta_solo_lo_que_pega(con, ropa):
    todas = list(sugerencias.disponibles(con).values())
    pega = [c for c in sugerencias.combinaciones([p for p in todas if p.papel != "capa"]) if not any(a.grave for a in estilo.avisos(c))]
    assert vestir.cuantos(todas) == len(pega) > 0
    v = vestir.versatilidad(todas)
    assert v[ropa["corto"]] < v[ropa["vaquero"]] <= 1


def test_un_cortavientos_no_abriga_como_una_cazadora(con):
    crear = lambda nombre: prendas.crear(con, {"nombre": nombre, "tipo": "cazadora", "grosor": "medio", "casa": "Madrid"}, "usuario", estado="activa")
    assert vestir.abrigo(crear("Cortavientos")) < 2 < vestir.abrigo(crear("Cazadora vaquera"))
