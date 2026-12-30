import pytest

from app import estilo
from app.prendas import Prenda


def p(id, papel, hexa, **k):
    return Prenda(id=id, estado="activa", nombre=f"P{id}", papel=papel, tono_hex=hexa, **k)


NEGRO, BLANCO, VAQUERO, BEIGE, MARINO = "#1a1a1c", "#eeeff2", "#33455b", "#d0bfb2", "#283247"
ROJO, ROSA, TURQUESA, PETROLEO, TOSTADO, CIRUELA = "#bc071d", "#e09aab", "#28b9a6", "#1b6e71", "#8a562e", "#58455a"


def textos(*prendas):
    return [a.texto for a in estilo.avisos(list(prendas))]


@pytest.mark.parametrize("a,b", [(ROJO, ROSA), (ROJO, TURQUESA), (ROJO, CIRUELA)])
def test_colores_que_se_pelean(a, b):
    r = estilo.avisos([p(1, "arriba", a), p(2, "capa", b), p(3, "abajo", NEGRO), p(4, "calzado", BLANCO)])
    assert r and r[0].grave and "P1" in r[0].texto and "P2" in r[0].texto


@pytest.mark.parametrize("a", [ROJO, ROSA, TURQUESA, PETROLEO, TOSTADO, CIRUELA, BEIGE, MARINO])
def test_un_color_con_neutros_y_vaquero_va_bien(a):
    assert textos(p(1, "arriba", a), p(2, "abajo", VAQUERO, tipo="vaquero"), p(3, "calzado", BLANCO)) == []


def test_tonos_tierra_y_verde_apagado_van_juntos():
    assert textos(p(1, "capa", "#9a9c86"), p(2, "arriba", BEIGE), p(3, "abajo", VAQUERO), p(4, "calzado", "#887f78")) == []


def test_deporte_con_traje_no():
    r = estilo.avisos([p(1, "abajo", BEIGE, formalidad=4), p(2, "calzado", BLANCO, formalidad=1), p(3, "arriba", MARINO, formalidad=2)])
    assert [(a.grave, "P1" in a.texto and "P2" in a.texto) for a in r] == [(True, True)]


def test_dos_prendas_gordas_avisa_sin_ser_grave():
    r = estilo.avisos([p(1, "capa", BEIGE, grosor="grueso"), p(2, "arriba", MARINO, grosor="grueso"), p(3, "abajo", NEGRO)])
    assert len(r) == 1 and not r[0].grave


def test_invierno_con_verano_no():
    r = estilo.avisos([p(1, "capa", BEIGE, temporadas=["invierno"]), p(2, "arriba", MARINO, temporadas=["primavera", "verano"]), p(3, "abajo", NEGRO)])
    assert r and r[0].grave


def test_camiseta_de_otono_bajo_el_plumifero_si():
    assert textos(p(1, "capa", BEIGE, temporadas=["invierno"]), p(2, "arriba", MARINO, temporadas=["primavera", "otoño"]), p(3, "abajo", NEGRO)) == []


def test_sin_datos_no_se_queja():
    assert textos(p(1, "arriba", None), p(2, "abajo", None), p(3, "calzado", None)) == []
