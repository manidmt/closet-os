from datetime import date, datetime, timedelta

import pytest

from app import db, outfits, prendas, sugerencias
from app.ia.base import CupoAgotado, Propuesta

from .conftest import vaciar

HOY = date(2026, 12, 30)
AHORA = datetime(2026, 12, 30, 10)


@pytest.fixture
def armario(con):
    def alta(nombre, tipo, hexa, estado="activa", **k):
        return prendas.crear(con, {"nombre": nombre, "tipo": tipo, "tono_hex": hexa, "casa": "Madrid", **k}, "usuario", estado=estado).id
    ids = {
        "jersey": alta("Jersey", "jersey", "#283247"), "rosa": alta("Camiseta rosa", "camiseta", "#e09aab"),
        "vaquero": alta("Vaquero", "vaquero", "#33455b"), "negro": alta("Pantalón", "pantalón", "#1a1a1c"),
        "botas": alta("Botas", "botas", "#887f78"), "rojo": alta("Cortavientos", "cazadora", "#bc071d"),
    }
    con.execute("DELETE FROM trabajos")
    return ids


def propuesta(*ids, titulo="Día gris", motivo="Porque sí"):
    return Propuesta(list(ids), titulo, motivo, "diario")


def pensar(ctx, *propuestas):
    ctx.ia.propuestas = list(propuestas)
    sugerencias.programar(ctx.con, AHORA)
    vaciar(ctx, AHORA)


def test_guarda_lo_que_tiene_sentido_y_descarta_lo_demas(ctx, armario):
    a = armario
    buena = [a["jersey"], a["vaquero"], a["botas"]]
    pensar(ctx, propuesta(*reversed(buena)), propuesta(*buena, titulo="repetida"),
           propuesta(a["rosa"], a["rojo"], a["negro"], a["botas"]),           # rosa con rojo
           propuesta(a["jersey"], a["vaquero"]),                              # sin calzado
           propuesta(a["jersey"], a["vaquero"], a["negro"], a["botas"]),      # dos pantalones
           propuesta(a["jersey"], a["vaquero"], 999))                         # inventada
    r = sugerencias.listar(ctx.con, HOY)
    assert [(s.prendas, s.titulo) for s in r] == [(buena, "Día gris")]        # siempre de arriba abajo


def test_a_la_ia_se_le_cuenta_lo_que_no_gusta(ctx, armario):
    a = armario
    malo = [a["jersey"], a["negro"], a["botas"]]
    sugerencias.valorar(ctx.con, malo, "no")
    pensar(ctx, propuesta(*malo), propuesta(a["jersey"], a["vaquero"], a["botas"]))
    assert ctx.ia.llamadas[-1][0] == "combinar" and ctx.ia.llamadas[-1][2] == [malo]
    assert [s.prendas for s in sugerencias.listar(ctx.con, HOY)] == [[a["jersey"], a["vaquero"], a["botas"]]]


def test_al_repensar_se_conserva_lo_que_gusta(ctx, armario):
    a = armario
    uno, dos = [a["jersey"], a["vaquero"], a["botas"]], [a["jersey"], a["negro"], a["botas"]]
    pensar(ctx, propuesta(*uno), propuesta(*dos))
    sugerencias.valorar(ctx.con, uno, "gusta")
    pensar(ctx, propuesta(a["rosa"], a["vaquero"], a["botas"]))
    assert {tuple(s.prendas): s.valor for s in sugerencias.listar(ctx.con, HOY)} == {tuple(uno): "gusta", (a["rosa"], a["vaquero"], a["botas"]): None}


def test_si_la_ia_no_da_nada_util_no_se_pierden_las_que_habia(ctx, armario):
    a = armario
    pensar(ctx, propuesta(a["jersey"], a["vaquero"], a["botas"]))
    pensar(ctx, propuesta(a["jersey"], 999))
    assert len(sugerencias.listar(ctx.con, HOY)) == 1


def test_una_prenda_archivada_o_en_otra_casa_quita_sus_outfits(ctx, armario):
    a = armario
    pensar(ctx, propuesta(a["jersey"], a["vaquero"], a["botas"]), propuesta(a["jersey"], a["negro"], a["botas"]))
    prendas.cambiar_estado(ctx.con, a["vaquero"], "archivada")
    assert [s.prendas for s in sugerencias.listar(ctx.con, HOY)] == [[a["jersey"], a["negro"], a["botas"]]]
    prendas.fijar_casa_actual(ctx.con, "Pueblo")
    assert sugerencias.listar(ctx.con, HOY) == []


def test_primero_lo_de_temporada(ctx, armario):
    a = armario
    prendas.actualizar(ctx.con, a["rosa"], {"temporadas": ["verano"]}, "usuario")
    pensar(ctx, propuesta(a["rosa"], a["vaquero"], a["botas"]), propuesta(a["jersey"], a["vaquero"], a["botas"]))
    assert [s.de_temporada for s in sugerencias.listar(ctx.con, HOY)] == [True, False]


def test_meter_ropa_nueva_repiensa_una_sola_vez_y_con_calma(ctx, armario):
    for _ in range(3):
        nueva = prendas.crear(ctx.con, {"nombre": "Nueva", "tipo": "jersey", "casa": "Madrid"}, "usuario")
        prendas.cambiar_estado(ctx.con, nueva.id, "activa")
    prendas.cambiar_estado(ctx.con, nueva.id, "activa")   # ya lo estaba
    filas = ctx.con.execute("SELECT * FROM trabajos WHERE tipo = 'sugerir_outfits'").fetchall()
    assert len(filas) == 1 and filas[0]["disponible"] > datetime.now().isoformat()
    assert sugerencias.estado(ctx.con)["pensando"] is False
    sugerencias.programar(ctx.con, AHORA)                  # «piensa ya» adelanta el que esperaba
    assert ctx.con.execute("SELECT COUNT(*) FROM trabajos WHERE tipo = 'sugerir_outfits'").fetchone()[0] == 1
    assert sugerencias.estado(ctx.con)["pensando"] is True


def test_sin_cupo_lo_dice(ctx, armario):
    ctx.ia.error = CupoAgotado("Cupo de IA agotado")
    sugerencias.programar(ctx.con, AHORA)
    vaciar(ctx, AHORA)
    assert sugerencias.estado(ctx.con) == {"pensando": False, "aviso": "Cupo de IA agotado"}


def test_sin_pantalon_o_calzado_no_se_gasta_ia(ctx, con):
    prendas.crear(con, {"nombre": "x", "tipo": "jersey", "casa": "Madrid"}, "usuario", estado="activa")
    with pytest.raises(ValueError, match="calzado"):
        sugerencias.programar(con, AHORA)


def test_otro_respeta_lo_fijado_y_no_repite(ctx, armario):
    a = armario
    uno, dos = [a["jersey"], a["vaquero"], a["botas"]], [a["jersey"], a["negro"], a["botas"]]
    pensar(ctx, propuesta(*uno), propuesta(*dos))
    assert sugerencias.otro(ctx.con, [a["negro"]], [], HOY).prendas == dos
    assert sugerencias.otro(ctx.con, [], [uno], HOY).prendas == dos
    # Agotadas las sugeridas, se inventa una que cumpla las reglas
    r = sugerencias.otro(ctx.con, [a["rosa"]], [uno, dos], HOY)
    assert r.origen == "reglas" and a["rosa"] in r.prendas and a["rojo"] not in r.prendas


def test_otro_nunca_ofrece_lo_descartado(ctx, con):
    ids = [prendas.crear(con, {"nombre": t, "tipo": t, "casa": "Madrid"}, "usuario", estado="activa").id for t in ("jersey", "vaquero", "botas")]
    assert sugerencias.otro(con, [], [], HOY).prendas == ids
    sugerencias.valorar(con, ids, "no")
    assert sugerencias.otro(con, [], [], HOY) is None


def test_mirar_junta_avisos_motivo_y_ultima_vez(ctx, armario):
    a = armario
    buena = [a["jersey"], a["vaquero"], a["botas"]]
    pensar(ctx, propuesta(*buena))
    outfits.registrar(ctx.con, date(2026, 12, 20), [a["botas"], *buena[:2]], True)
    m = sugerencias.mirar(ctx.con, buena)
    assert (m["titulo"], m["puesto"], m["avisos"], m["valor"]) == ("Día gris", "2026-12-20", [], None)
    m = sugerencias.mirar(ctx.con, [a["rosa"], a["rojo"], a["negro"], a["botas"]])
    assert m["titulo"] is None and m["avisos"][0].grave


def test_valorar_se_puede_deshacer(ctx, armario):
    a = armario
    propio = [a["jersey"], a["negro"], a["botas"]]
    sugerencias.valorar(ctx.con, propio, "gusta")
    assert [(s.prendas, s.origen) for s in sugerencias.listar(ctx.con, HOY)] == [(propio, "mia")]
    sugerencias.valorar(ctx.con, propio, None)
    assert sugerencias.listar(ctx.con, HOY) == []
    with pytest.raises(ValueError):
        sugerencias.valorar(ctx.con, propio, "regular")


def test_un_agente_puede_proponer_pero_no_cualquier_cosa(ctx, armario):
    a = armario
    sugerencias.proponer(ctx.con, [a["botas"], a["jersey"], a["vaquero"]], "Sábado", "Todo apagado")
    assert sugerencias.listar(ctx.con, HOY)[0].titulo == "Sábado"
    with pytest.raises(ValueError, match="pelean"):
        sugerencias.proponer(ctx.con, [a["rosa"], a["rojo"], a["negro"], a["botas"]], "x", "x")
    with pytest.raises(ValueError, match="calzado"):
        sugerencias.proponer(ctx.con, [a["rosa"], a["negro"]], "x", "x")


def test_lo_de_otono_vale_en_invierno_y_lo_de_verano_no(ctx, armario):
    a = armario
    prendas.actualizar(ctx.con, a["jersey"], {"temporadas": ["primavera", "otoño"]}, "usuario")
    prendas.actualizar(ctx.con, a["rosa"], {"temporadas": ["primavera", "verano"]}, "usuario")
    pensar(ctx, propuesta(a["jersey"], a["vaquero"], a["botas"]), propuesta(a["rosa"], a["vaquero"], a["botas"]))
    assert {s.prendas[0]: s.de_temporada for s in sugerencias.listar(ctx.con, HOY)} == {a["jersey"]: True, a["rosa"]: False}


def test_combinaciones_con_y_sin_capa_y_respetando_lo_fijado(con):
    ids = {n: prendas.crear(con, {"nombre": n, "tipo": t}, "usuario", "activa").id for n, t in
           (("A", "camiseta"), ("B", "jersey"), ("C", "vaquero"), ("D", "botas"), ("E", "abrigo"), ("F", "gorra"))}
    mias = [prendas.obtener(con, i) for i in ids.values()]
    todas = [{p.nombre for p in o} for o in sugerencias.combinaciones(mias)]
    assert sorted("".join(sorted(o)) for o in todas) == ["ACD", "ACDE", "BCD", "BCDE"]
    assert len(list(sugerencias.combinaciones(mias, [prendas.obtener(con, ids["E"]), prendas.obtener(con, ids["B"])]))) == 1
