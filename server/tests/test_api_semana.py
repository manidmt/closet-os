import dataclasses
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app import outfits, prendas, tiempo
from app.main import crear_app

from .conftest import hacer_jpg
from .test_mcp import usar  # noqa: F401
from .test_tiempo import Red, respuesta
from .test_vestir import meter

HOY = date(2026, 12, 30)


@pytest.fixture(autouse=True)
def red(monkeypatch):
    monkeypatch.setattr(tiempo, "hoy", lambda: HOY)
    r = Red(respuesta(maxima=9, minima=3))
    monkeypatch.setattr(tiempo, "_pedir", r)
    return r


@pytest.fixture
def cliente(ctx):
    return TestClient(crear_app(dataclasses.replace(ctx.ajustes, sin_acceso=True)))


@pytest.fixture
def ropa(con):
    return meter(con)


def test_la_semana_primero_sin_tiempo_y_luego_con_el(cliente, ropa, red):
    s = cliente.get("/api/semana").json()
    assert s["tiempo"]["pedir"] and s["hoy"] == "2026-12-30" and len(s["dias"]) == 7 and not red.pedidas
    assert cliente.post("/api/semana/tiempo").json() == {"nuevo": True}
    assert cliente.get("/api/semana").json()["dias"][0]["tiempo"]["maxima"] == 9
    assert cliente.post("/api/semana/tiempo").json() == {"nuevo": False} and len(red.pedidas) == 1


def test_fijar_un_dia_y_soltarlo(cliente, ropa, con):
    look = [ropa["jersey azul"], ropa["vaquero"], ropa["deportivas"]]
    r = cliente.put("/api/semana/2027-01-02", json={"prendas": look})
    assert r.status_code == 200 and r.json()["estado"] == "planificado"
    dia = cliente.get("/api/semana").json()["dias"][3]
    assert (dia["fecha"], dia["estado"], dia["prendas"]) == ("2027-01-02", "plan", look)
    assert cliente.put("/api/semana/2026-12-29", json={"prendas": look}).status_code == 422
    assert cliente.delete("/api/semana/2027-01-02").status_code == 204
    assert cliente.get("/api/semana").json()["dias"][3]["estado"] == "propuesta"


def test_me_lo_pongo_dos_veces_es_una(cliente, ropa, con):
    look = cliente.get("/api/semana").json()["dias"][0]["prendas"]
    ids = {cliente.post("/api/dias", json={"prendas": look, "fecha": "2026-12-30"}).json()["id"] for _ in range(2)}
    assert len(ids) == 1 and cliente.get("/api/semana").json()["dias"][0]["estado"] == "puesto"
    assert cliente.post("/api/dias", json={"prendas": look, "fecha": "2026-12-31"}).status_code == 422


def test_otro_para_un_dia(cliente, ropa):
    visto = cliente.get("/api/semana").json()["dias"][1]["prendas"]
    r = cliente.post("/api/semana/2026-12-31/otro", json={"fijas": [visto[-1]], "vistos": [visto]}).json()
    assert visto[-1] in r["prendas"] and r["prendas"] != visto


def test_la_foto_puede_sustituir_lo_de_la_manana(cliente, ropa, con):
    look = [ropa["jersey azul"], ropa["vaquero"], ropa["deportivas"]]
    antes = cliente.post("/api/dias", json={"prendas": look}).json()["id"]
    foto = outfits.recibir_foto(con, hacer_jpg(), "k", HOY)
    decisiones = [{"accion": "mia", "prenda_id": i} for i in look]
    assert cliente.post(f"/api/dias/{foto.id}/confirmar", json={"decisiones": decisiones, "sustituye": [antes]}).status_code == 200
    assert [d["id"] for d in cliente.get("/api/dias?desde=2026-12-30&hasta=2026-12-30").json()] == [foto.id]


def test_ciudades(cliente, red):
    red.cuerpo = {"results": [{"name": "Segovia", "latitude": 37.18817, "longitude": -3.60667, "country": "España", "admin1": "Andalucía"}]}
    assert cliente.get("/api/ciudades?texto=Segovia").json()[0]["lat"] == 37.19
    assert cliente.get("/api/casas/ciudades").json() == {"Pueblo": None, "Playa": None, "Madrid": "Madrid"}
    assert cliente.put("/api/casas/Pueblo/ciudad", json={"nombre": "Segovia", "lat": 37.19, "lon": -3.61}).json()["Pueblo"] == "Segovia"
    assert cliente.put("/api/casas/Pueblo/ciudad", json={"nombre": "Segovia", "lat": 370, "lon": 0}).status_code == 422
    red.error = httpx.ConnectError("sin red")
    r = cliente.get("/api/ciudades?texto=Segovia")
    assert r.status_code == 502 and "buscador" in r.json()["detail"]


def test_un_viaje_de_principio_a_fin(cliente, ropa, con):
    assert cliente.get("/api/maleta").json() is None
    m = cliente.post("/api/maleta", json={"casa": "Pueblo", "ida": "2027-01-02", "vuelta": "2027-01-06"}).json()
    assert m["estado"] == "preparando" and len(m["dias"]) == 5 and m["outfits"] > 3
    fuera, dentro = m["prendas"][0], m["prendas"][1]
    otra = next(i for i in ropa.values() if i not in m["prendas"])
    m = cliente.patch(f"/api/maleta/{m['id']}", json={"quitar": [fuera], "poner": [otra]}).json()
    assert fuera not in m["prendas"] and otra in m["prendas"]
    assert cliente.put(f"/api/maleta/{m['id']}/prendas/{dentro}", json={"dentro": True}).json()["marcadas"] == [dentro]
    m = cliente.post(f"/api/maleta/{m['id']}/llegar", json={"prendas": m["prendas"]}).json()
    assert m["estado"] == "alli" and cliente.get("/api/casas").json()["actual"] == "Pueblo"
    assert cliente.delete(f"/api/maleta/{m['id']}").status_code == 422
    assert cliente.post(f"/api/maleta/{m['id']}/volver", json={"se_quedan": [dentro]}).status_code == 204
    assert cliente.get("/api/maleta").json() is None and prendas.obtener(con, dentro).casa == "Pueblo" and prendas.obtener(con, otra).casa == "Madrid"


def test_un_viaje_a_otra_ciudad_se_puede_borrar(cliente, ropa):
    m = cliente.post("/api/maleta", json={"ciudad": {"nombre": "Roma", "lat": 41.89, "lon": 12.48}, "ida": "2026-12-31", "vuelta": "2027-01-01"}).json()
    assert (m["nombre"], m["casa"], m["ciudad"]) == ("Roma", None, "Roma")
    assert cliente.delete(f"/api/maleta/{m['id']}").status_code == 204 and cliente.get("/api/maleta").json() is None
    assert cliente.post("/api/maleta", json={"ida": "2026-12-31", "vuelta": "2027-01-01"}).status_code == 422


def test_mcp_semana_y_maleta(usar, ropa, con):  # noqa: F811
    s = usar("ver_semana")[0]
    assert len(s["dias"]) == 7 and s["dias"][0]["tiempo"]["maxima"] == 9 and s["dias"][0]["prendas"][0]["nombre"] and "ropa" not in s["dias"][0]
    look = [ropa["jersey azul"], ropa["vaquero"], ropa["deportivas"]]
    usar("planificar_outfit", fecha="2027-01-01", prenda_ids=look)
    assert [p["id"] for p in usar("ver_semana")[0]["dias"][2]["prendas"]] == look
    m = usar("hacer_maleta", ida="2027-01-02", vuelta="2027-01-04", casa="Pueblo")[0]
    assert m["meter"] and usar("ver_maleta")[0]["meter"] == m["meter"]
    with pytest.raises(Exception, match="Pueblo"):
        usar("hacer_maleta", ida="2027-01-02", vuelta="2027-01-04", casa="Playa")
