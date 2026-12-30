import json

import pytest

from app import notion_viejo, prendas


@pytest.fixture
def viejas(con, tmp_path):
    ruta = tmp_path / "v.json"
    ruta.write_text(json.dumps([
        {"id": "a", "nombre": "AirForce Blancas", "papel": "calzado", "casa": "Madrid", "usos": 120},
        {"id": "b", "nombre": "Converse Negras", "papel": "calzado", "casa": "Pueblo", "usos": 20},
        {"id": "c", "nombre": "Camiseta blanca", "papel": "arriba", "casa": None, "usos": 9}]))
    assert notion_viejo.cargar(con, ruta) == 3 and notion_viejo.cargar(con, ruta) == 3
    return con


def test_propone_por_papel_y_palabras(viejas):
    p = prendas.crear(viejas, {"nombre": "Air Force 1 blanca", "tipo": "zapatillas", "marca": "Nike"}, "usuario")
    assert [v.id for v in notion_viejo.equivalentes(viejas, p)] == ["a"]


def test_sin_parecido_no_propone_nada(viejas):
    assert notion_viejo.equivalentes(viejas, prendas.crear(viejas, {"nombre": "Mocasines burdeos", "tipo": "mocasines"}, "usuario")) == []


def test_heredar_dos_veces_no_duplica_usos(viejas):
    p = prendas.crear(viejas, {"nombre": "Air Force", "tipo": "zapatillas", "casa": "Pueblo"}, "foto")
    for _ in range(2):
        r = notion_viejo.heredar(viejas, p.id, "a")
        assert (r.usos, r.casa) == (120, "Madrid")
    otra = prendas.crear(viejas, {"nombre": "Air Force", "tipo": "zapatillas"}, "foto")
    assert notion_viejo.equivalentes(viejas, otra) == []        # ya está asignada
    with pytest.raises(ValueError):
        notion_viejo.heredar(viejas, otra.id, "a")
