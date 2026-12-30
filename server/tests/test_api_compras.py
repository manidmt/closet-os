import dataclasses

import pytest
from fastapi.testclient import TestClient

from app import prendas
from app.main import crear_app

from .conftest import hacer_jpg


@pytest.fixture
def cliente(ctx):
    for nombre, tipo, tono in (("Camiseta", "camiseta", "crudo"), ("Jersey", "jersey", "burdeos"), ("Botas", "botas", "topo"), ("Vaquero", "vaquero", "vaquero oscuro")):
        prendas.crear(ctx.con, {"nombre": nombre, "tipo": tipo, "tono": tono, "casa": "Madrid"}, "usuario", estado="activa")
    return TestClient(crear_app(dataclasses.replace(ctx.ajustes, sin_acceso=True)))


def activas(cliente):
    return {p["nombre"] for p in cliente.get("/api/prendas").json()}


def test_de_la_referencia_al_armario(cliente, ctx):
    r = cliente.post("/api/compras", json={"texto": "4860/106/505"}).json()
    pid = r["prenda"]["id"]
    assert r["prenda"]["estado"] == "deseada" and r["siguiente"] == "esperar"
    v = cliente.get(f"/api/compras/{pid}").json()
    assert v["valor"] == "pendiente" and {s["papel"] for s in v["si_fuera"]} >= {"abajo", "calzado", "arriba"}
    cliente.patch(f"/api/prendas/{pid}", json={"tipo": "chino", "tono": "verde oliva", "nombre": "Chino"})
    v = cliente.get(f"/api/compras/{pid}").json()
    assert v["valor"] == "si" and v["ejemplos"] and pid in v["ejemplos"][0] and v["estilo"][0]["pauta"] == "Old money"
    assert cliente.get("/api/compras").json() == [{"id": pid, "valor": "si", "titulo": "Sí, te vendría bien"}]
    assert "Chino" not in activas(cliente)
    assert cliente.post("/api/dias", json={"prendas": [pid]}).status_code == 422
    assert cliente.post(f"/api/compras/{pid}/comprada").json()["casa"] == "Madrid"
    assert "Chino" in activas(cliente)
    assert cliente.post(f"/api/compras/{pid}/descartar").status_code == 422


def test_foto_y_pagina_tambien_acaban_en_deseada(cliente):
    foto = lambda: cliente.post("/api/compras/foto", data={"modo": "captura", "clave": "abc"}, files={"foto": ("a.jpg", hacer_jpg())}).json()["prenda"]
    una = foto()
    assert una["estado"] == "deseada" and foto()["id"] == una["id"]
    pagina = {"url": "https://tienda.example.com/x", "jsonld": ['{"@type": "Product", "name": "Camisa de lino"}'], "metas": {}, "texto": "", "imagenes": []}
    p = cliente.post("/api/compras/pagina", json=pagina).json()["prenda"]
    assert (p["estado"], p["nombre"]) == ("deseada", "Camisa de lino")
    assert cliente.post(f"/api/compras/{p['id']}/descartar").json()["estado"] == "archivada"
    assert activas(cliente) == {"Camiseta", "Jersey", "Botas", "Vaquero"}


def test_si_ya_la_tiene_no_la_duplica(cliente, ctx):
    prendas.crear(ctx.con, {"nombre": "La mía", "marca": "Zara", "referencia": "4860/106", "codigo_color": "505"}, "tienda", estado="activa")
    r = cliente.post("/api/compras", json={"texto": "4860/106/505"}).json()
    assert r["prenda"] is None and [p["nombre"] for p in r["ya_existe"]] == ["La mía"]


def test_un_borrador_pasa_a_deseada(cliente):
    pid = cliente.post("/api/altas", json={"texto": "4860/106/505"}).json()["prenda"]["id"]
    assert cliente.post(f"/api/compras/{pid}/desear").json()["estado"] == "deseada"
    assert cliente.get("/api/prendas?estado=borrador").json() == []


def test_huecos_y_estilos(cliente):
    q = cliente.get("/api/compras/huecos").json()
    assert q["huecos"] and q["huecos"][0]["prenda"]["tono_hex"].startswith("#") and len(q["epocas"]) == 2
    e = cliente.get("/api/estilos/Old money").json()
    assert e["pauta"]["propuesta"] and len(e["tienes"]) == 4 and e["falta"]
    r = cliente.put("/api/estilos/Old money", json={"texto": "Mía", "si": {"tipo": ["jersey"]}, "no": {}})
    assert r.json()["propuesta"] is False and cliente.get("/api/estilos").json()[0]["texto"] == "Mía"
    assert cliente.put("/api/estilos/x", json={"si": {"tejido": ["mithril"]}}).status_code == 422
    assert cliente.delete("/api/estilos/Old money").status_code == 204
    assert cliente.get("/api/estilos").json()[0]["propuesta"] is True
    assert cliente.get("/api/estilos/nada").status_code == 404


def test_ideas_desde_la_pantalla(cliente, ctx):
    from app import fotos
    h = cliente.get("/api/compras/huecos").json()["huecos"][0]
    assert h["busqueda"] == "sin_buscar" and h["ideas"] == []
    nombre = h["prenda"]["nombre"]
    assert cliente.post("/api/compras/ideas", json={"para": nombre}).json() == {"busqueda": "buscando"}
    assert cliente.get("/api/compras/huecos").json()["huecos"][0]["busqueda"] == "buscando"
    assert cliente.post("/api/compras/ideas", json={"para": "Traje de luces"}).status_code == 404
    f = fotos.guardar(ctx.con, hacer_jpg(), "plano", "tienda")
    iid = ctx.con.execute("INSERT INTO ideas (para, nombre, tienda, precio, foto_id, vista) VALUES (?, 'Finero', 'Bexley', 99, ?, '2100-01-01')", (nombre, f.id)).lastrowid
    assert cliente.get("/api/compras/huecos").json()["huecos"][0]["ideas"][0]["tienda"] == "Bexley"
    assert cliente.post(f"/api/compras/ideas/{iid}/desear").json()["prenda"]["estado"] == "deseada"
    assert cliente.post("/api/compras/ideas/999/desear").status_code == 404
