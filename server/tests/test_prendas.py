
import pytest

from app import prendas
from app.prendas import actualizar, buscar, crear


def test_la_tienda_no_pisa_al_usuario(con):
    p = crear(con, {"nombre": "Pantalón", "corte": "recto"}, "foto")
    actualizar(con, p.id, {"corte": "balloon"}, "usuario")
    r = actualizar(con, p.id, {"corte": "slim", "talla": "42"}, "tienda")
    assert (r.corte, r.talla) == ("balloon", "42")
    assert r.origenes["corte"] == "usuario" and r.origenes["talla"] == "tienda"


def test_lo_que_borra_el_usuario_no_vuelve(con):
    p = crear(con, {"nombre": "Polo", "estampado": "rayas"}, "foto")
    actualizar(con, p.id, {"estampado": None}, "usuario")
    assert actualizar(con, p.id, {"estampado": "rayas"}, "tienda").estampado is None


def test_un_dato_vacio_de_la_tienda_no_borra_el_de_la_foto(con):
    p = crear(con, {"nombre": "Polo", "tejido": "algodón"}, "foto")
    assert actualizar(con, p.id, {"tejido": None}, "tienda").tejido == "algodón"


def test_corte_fuera_del_vocabulario_se_rechaza(con):
    with pytest.raises(ValueError, match="corte"):
        crear(con, {"nombre": "X", "corte": "skinny"}, "usuario")


@pytest.mark.parametrize("campo,valor", [("formalidad", 6), ("logo", "enorme"), ("inventado", 1), ("casa", "Luna")])
def test_valores_invalidos_se_rechazan(con, campo, valor):
    with pytest.raises(ValueError, match=campo):
        crear(con, {"nombre": "X", campo: valor}, "usuario")


def test_el_papel_sale_del_tipo(con):
    assert crear(con, {"nombre": "Balloon", "tipo": "pantalón"}, "tienda").papel == "abajo"


def test_buscar_combina_filtros(con):
    a = crear(con, {"nombre": "Balloon caqui", "tipo": "pantalón", "casa": "Madrid", "tono": "caqui", "estilos": ["urbano"]}, "usuario", estado="activa")
    crear(con, {"nombre": "Chino", "tipo": "pantalón", "casa": "Pueblo"}, "usuario", estado="activa")
    crear(con, {"nombre": "Borrador", "tipo": "pantalón", "casa": "Madrid"}, "usuario")
    assert [p.id for p in buscar(con, papel="abajo", casa="Madrid")] == [a.id]
    assert [p.id for p in buscar(con, texto="BALLÓON", estilo="urbano", tono="caqui")] == [a.id]
    assert buscar(con, estilo="old money") == []
    assert len(buscar(con, estado=None)) == 3


def test_por_referencia_distingue_color(con):
    a = crear(con, {"nombre": "A", "marca": "Zara", "referencia": "4860/106", "codigo_color": "505"}, "tienda")
    crear(con, {"nombre": "B", "marca": "Zara", "referencia": "4860/106", "codigo_color": "800"}, "tienda")
    assert [p.id for p in prendas.por_referencia(con, "Zara", "4860/106", "505")] == [a.id]
    assert len(prendas.por_referencia(con, "Zara", "4860/106", None)) == 2


def test_casa_actual(con):
    assert prendas.casas(con) == ["Pueblo", "Playa", "Madrid"]
    prendas.fijar_casa_actual(con, "Playa")
    assert prendas.casa_actual(con) == "Playa"
    with pytest.raises(ValueError):
        prendas.fijar_casa_actual(con, "Luna")


def test_renombrar_casa_arrastra_prendas_y_no_se_borra_si_tiene(con):
    p = crear(con, {"nombre": "X", "casa": "Madrid"}, "usuario", estado="activa")
    prendas.guardar_casas(con, [("Pueblo", "Pueblo"), ("Playa", "Playa"), ("Madrid", "Piso")])
    assert prendas.obtener(con, p.id).casa == "Piso"
    with pytest.raises(ValueError, match="Piso"):
        prendas.guardar_casas(con, [("Pueblo", "Pueblo"), ("Playa", "Playa")])


def test_cambiar_el_tono_a_mano_cambia_tambien_su_color(con):
    p = crear(con, {"nombre": "X", "tono": "marfil", "tono_hex": "#f2e9d5"}, "tienda")
    r = actualizar(con, p.id, {"tono": "burdeos"}, "usuario")
    assert r.tono_hex == "#541f2b" and r.origenes["tono_hex"] == "usuario"


@pytest.mark.parametrize("campo,valor", [("precio", "caro"), ("nombre", 3), ("fecha_compra", "ayer"), ("tono_hex", "rojo"), ("precio", True)])
def test_tipos_de_dato(con, campo, valor):
    with pytest.raises(ValueError, match=campo):
        crear(con, {campo: valor}, "usuario")
