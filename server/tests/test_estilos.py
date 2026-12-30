import pytest

from app import estilos
from app.prendas import Prenda


def p(tipo, papel="arriba", **k):
    return Prenda(id=1, estado="activa", nombre="P", tipo=tipo, papel=papel, **k)


@pytest.fixture
def old(con):
    return estilos.obtener(con, "old money")


def test_viene_una_propuesta_y_se_nota_que_lo_es(con):
    assert [(e.nombre, e.propuesta) for e in estilos.listar(con)] == [("Old money", True)]


def test_al_cambiarla_es_del_usuario_y_al_borrarla_vuelve_la_de_partida(con, old):
    suya = estilos.guardar(con, "Old Money", "La mía", {"tejido": ["lana", "lana"]}, {"logo": ["grande"]})
    assert (suya.nombre, suya.propuesta, suya.si, suya.no) == ("Old money", False, {"tejido": ["lana"]}, {"logo": ["grande"]})
    assert len(estilos.listar(con)) == 1
    estilos.borrar(con, "old money")
    assert estilos.obtener(con, "Old money") == old


def test_se_pueden_escribir_otros(con):
    estilos.guardar(con, "Verano en Cádiz", "", {"tejido": ["lino"]}, {})
    assert [e.nombre for e in estilos.listar(con)] == ["Old money", "Verano en Cádiz"]
    estilos.borrar(con, "Verano en Cádiz")
    with pytest.raises(LookupError):
        estilos.obtener(con, "Verano en Cádiz")


@pytest.mark.parametrize("nombre,si,no", [("", {}, {}), ("a/b", {}, {}), ("x", {"marca": ["Zara"]}, {}), ("x", {"tejido": ["terciopelo"]}, {}), ("x", {"tono": ["negro"]}, {"tono": ["negro"]})])
def test_no_guarda_lo_que_no_se_entiende(con, nombre, si, no):
    with pytest.raises(ValueError):
        estilos.guardar(con, nombre, "", si, no)


def test_dice_por_que_encaja_y_por_que_no(old):
    jersey = estilos.evaluar(p("jersey", tono="azul marino", tono_hex="#1b1d26", tejido="lana", corte="regular", logo="ninguno"), old)
    assert jersey.nivel == "encaja" and jersey.a_favor == ["jersey", "azul marino", "lana", "corte regular", "sin logo"]
    correr = estilos.evaluar(p("zapatillas", "calzado", tono="turquesa", tejido="técnico", logo="grande"), old)
    assert correr.nivel == "no" and correr.en_contra == ["turquesa", "técnico", "logo grande"]


def test_lo_que_no_se_sabe_no_cuenta_en_contra(old):
    e = estilos.evaluar(p("pantalón", "abajo", tono="beige", logo="ninguno"), old)
    assert e.nivel == "encaja" and e.sin_saber == ["tejido", "corte"]
    nada = estilos.evaluar(p("vaquero", "abajo"), old)
    assert nada.nivel == "a medias" and "tono" in nada.sin_saber


def test_un_tono_medido_vale_si_queda_cerca_pero_un_negro_no_es_un_azul_noche(old):
    assert estilos.evaluar(p("gabardina", "capa", tono="verde pistacho", tono_hex="#9a9c86"), old).a_favor == ["gabardina", "verde pistacho, casi verde salvia"]
    assert estilos.evaluar(p("pantalón", "abajo", tono="negro", tono_hex="#1a1a1c"), old).a_favor == ["pantalón"]


def test_manda_la_pauta_del_usuario(con):
    sudadera = p("sudadera", tono="hueso", logo="ninguno")
    assert estilos.evaluar(sudadera, estilos.obtener(con, "Old money")).nivel != "encaja"
    mia = estilos.guardar(con, "Old money", "", {"tipo": ["sudadera"], "tono": ["hueso"]}, {})
    assert estilos.evaluar(sudadera, mia).nivel == "encaja"
