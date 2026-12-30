import dataclasses

import pytest
from fastapi.testclient import TestClient

from app import looks
from app.ia.base import Analisis, Vista
from app.main import crear_app
from app.prendas import crear

from .conftest import hacer_jpg, vaciar


@pytest.fixture
def cliente(ctx):
    return TestClient(crear_app(dataclasses.replace(ctx.ajustes, sin_acceso=True)))


def test_sin_acceso_nada(ctx):
    c = TestClient(crear_app(ctx.ajustes))
    assert {c.get("/api/looks").status_code, c.get("/api/resumen").status_code, c.post("/api/looks/enlace", json={"url": "https://a.es/b.jpg"}).status_code} <= {401, 403}


def test_de_la_foto_al_outfit(cliente, ctx):
    a, b, botas = (crear(ctx.con, {"nombre": n, "tipo": n, "tono": "negro", "casa": "Madrid"}, "usuario", estado="activa").id for n in ("polo", "camiseta", "botas"))
    ctx.ia.analisis["look"] = Analisis([Vista(tipo="polo", papel="arriba", tono="negro")], personas=1)
    l = cliente.post("/api/looks/foto", files={"foto": ("a.jpg", hacer_jpg())}, data={"clave": "k"}).json()
    assert l["procesado"] is False and l["prendas"] == []
    vaciar(ctx)
    ruta = f"/api/looks/{l['id']}"
    assert cliente.get(ruta).json()["prendas"] == [a, botas]
    assert cliente.put(f"{ruta}/prenda", json={"zona": "arriba", "prenda_id": b}).json()["prendas"] == [b, botas]
    assert cliente.put(f"{ruta}/prenda", json={"zona": "arriba", "prenda_id": botas}).status_code == 422
    assert [x["id"] for x in cliente.get("/api/looks").json()] == [l["id"]] and cliente.get("/api/dias?desde=2000-01-01&hasta=2100-01-01").json() == []
    assert cliente.get(f"/api/fotos/{l['foto_id']}").status_code == 200
    assert cliente.delete(ruta).status_code == 204 and cliente.get(ruta).status_code == 404 and cliente.get(f"/api/fotos/{l['foto_id']}").status_code == 404


def test_lo_que_no_es_una_foto(cliente):
    assert cliente.post("/api/looks/foto", files={"foto": ("a.jpg", b"hola")}, data={"clave": "k"}).status_code == 422
    r = cliente.post("/api/looks/enlace", json={"url": "https://127.0.0.1/a.jpg"})
    assert r.status_code == 422 and r.json()["detail"] == looks.NO_DEJA


def test_resumen(cliente):
    assert cliente.get("/api/resumen").json()["dias"] == 0 and cliente.get("/api/resumen?anio=1").status_code == 422
