import dataclasses
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import altas, notion_viejo, prendas
from app.main import crear_app
from app.tiendas import mango

from .conftest import hacer_jpg


@pytest.fixture
def cliente(ctx):
    return TestClient(crear_app(dataclasses.replace(ctx.ajustes, sin_acceso=True)))


def test_todo_exige_acceso(ctx):
    c = TestClient(crear_app(ctx.ajustes))
    for ruta in ("/", "/api/prendas", "/api/fotos/1", "/openapi.json", "/no-existe"):
        assert c.get(ruta).status_code in (401, 403), ruta
    assert c.post("/api/altas", json={"texto": "4860/106"}).status_code in (401, 403)
    assert prendas.buscar(ctx.con, estado=None) == []


def test_escritura_desde_otro_origen_403(cliente):
    datos = {"texto": "4860/106/505"}
    assert cliente.post("/api/altas", json=datos, headers={"Origin": "https://otro.com"}).status_code == 403
    assert cliente.post("/api/altas", json=datos, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert cliente.post("/api/altas", json=datos, headers={"Origin": "http://testserver"}).status_code == 200


def test_editar_guarda_origen_usuario_y_estado(cliente, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Pantalón", "corte": "slim"}, "tienda")
    r = cliente.patch(f"/api/prendas/{p.id}", json={"corte": "balloon", "estado": "activa"})
    assert r.status_code == 200 and (r.json()["corte"], r.json()["origenes"]["corte"], r.json()["estado"]) == ("balloon", "usuario", "activa")
    malo = cliente.patch(f"/api/prendas/{p.id}", json={"corte": "skinny"})
    assert malo.status_code == 422 and "corte" in malo.json()["detail"]
    assert cliente.patch("/api/prendas/999", json={"corte": "slim"}).status_code == 404


def test_editar_es_todo_o_nada(cliente, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Pantalón"}, "tienda")
    assert cliente.patch(f"/api/prendas/{p.id}", json={"nombre": "Otro", "estado": "volando"}).status_code == 422
    assert prendas.obtener(ctx.con, p.id).nombre == "Pantalón"


def test_filtros(cliente, ctx):
    prendas.crear(ctx.con, {"nombre": "A", "tipo": "pantalón", "casa": "Madrid"}, "usuario", estado="activa")
    prendas.crear(ctx.con, {"nombre": "B", "tipo": "polo", "casa": "Pueblo"}, "usuario", estado="activa")
    prendas.crear(ctx.con, {"nombre": "C"}, "usuario")
    nombres = lambda q: [p["nombre"] for p in cliente.get("/api/prendas" + q).json()]
    assert nombres("?casa=Madrid&papel=abajo") == ["A"] and nombres("") == ["B", "A"] and nombres("?estado=borrador") == ["C"]
    assert nombres("?sin_usar_desde=2026-01-01") == ["B", "A"]


def test_detalle_trae_fotos_y_situacion(cliente, ctx):
    pid = cliente.post("/api/altas", json={"texto": "4860/106/505"}).json()["prenda"]["id"]
    d = cliente.get(f"/api/prendas/{pid}").json()
    assert d["fotos"] == [] and d["siguiente"] == "esperar"


def test_alta_que_no_se_entiende_422(cliente):
    r = cliente.post("/api/altas", json={"texto": "hola"})
    assert r.status_code == 422 and "referencia" in r.json()["detail"]


def test_alta_repetida(cliente, ctx, monkeypatch):
    prendas.crear(ctx.con, {"marca": "Zara", "referencia": "4860/106", "codigo_color": "505"}, "tienda", estado="activa")
    assert len(cliente.post("/api/altas", json={"texto": "4860/106/505"}).json()["ya_existe"]) == 1
    assert cliente.post("/api/altas", json={"texto": "4860/106/505", "forzar": True}).json()["prenda"]
    monkeypatch.setattr(mango, "colores", lambda r: ["99"])
    assert cliente.post("/api/altas", json={"texto": "87070616"}).json()["colores"][0][0] == "99"


def test_alta_pagina(cliente):
    pagina = json.loads((Path(__file__).parent / "datos" / "zara_4860106.json").read_text())
    assert cliente.post("/api/altas/pagina", json=pagina).json()["siguiente"] == "bajar_fotos"


def subir(cliente, contenido, clave="k1", **datos):
    return cliente.post("/api/altas/foto", data={"modo": "prenda", "clave": clave, **datos}, files={"foto": ("a.jpg", contenido, "image/jpeg")})


def test_subir_dos_veces_misma_clave_una_prenda(cliente, ctx, jpg):
    a, b = subir(cliente, jpg).json(), subir(cliente, jpg).json()
    assert a["prenda"]["id"] == b["prenda"]["id"] and len(prendas.buscar(ctx.con, estado=None)) == 1
    assert ctx.con.execute("SELECT COUNT(*) FROM trabajos").fetchone()[0] == 1


def test_no_es_imagen_422_y_no_deja_borrador(cliente, ctx):
    assert subir(cliente, b"<html>").status_code == 422
    assert prendas.buscar(ctx.con, estado=None) == []


def test_mas_de_25_mb_413(cliente):
    assert subir(cliente, b"0" * (25 * 1024 * 1024 + 1)).status_code == 413


def test_foto_de_tienda_y_miniatura(cliente, ctx):
    pagina = json.loads((Path(__file__).parent / "datos" / "zara_4860106.json").read_text())
    p = cliente.post("/api/altas/pagina", json=pagina).json()["prenda"]
    url = p["fotos_pendientes"][0][0]
    r = cliente.post(f"/api/prendas/{p['id']}/foto-tienda", data={"url": url}, files={"foto": ("a.jpg", hacer_jpg((640, 900)), "image/jpeg")})
    assert r.status_code == 200
    m = cliente.get(f"/api/fotos/{r.json()['foto_id']}?ancho=320")
    assert m.headers["content-type"] == "image/webp" and "private" in m.headers["cache-control"]
    assert cliente.get(f"/api/fotos/{r.json()['foto_id']}?ancho=5000").status_code == 422
    mala = cliente.post(f"/api/prendas/{p['id']}/foto-tienda", data={"url": "https://x.com/a"}, files={"foto": ("a.jpg", hacer_jpg(), "image/jpeg")})
    assert mala.status_code == 422


def test_plano_y_foto_principal(cliente, ctx, jpg):
    pid = subir(cliente, jpg).json()["prenda"]["id"]
    foto = cliente.get(f"/api/prendas/{pid}").json()["fotos"][0]
    assert foto["procedencia"] == "mia"
    assert cliente.post(f"/api/prendas/{pid}/plano").status_code == 202
    assert cliente.post(f"/api/prendas/{pid}/foto-principal", json={"foto_id": foto["id"]}).json()["foto_id"] == foto["id"]


def test_equivalentes_y_heredar(cliente, ctx, tmp_path):
    (tmp_path / "v.json").write_text(json.dumps([{"id": "a", "nombre": "AirForce Blancas", "papel": "calzado", "casa": "Pueblo", "usos": 120}]))
    notion_viejo.cargar(ctx.con, tmp_path / "v.json")
    p = prendas.crear(ctx.con, {"nombre": "Air Force", "tipo": "zapatillas"}, "usuario")
    assert cliente.get(f"/api/prendas/{p.id}/equivalentes").json()[0]["usos"] == 120
    assert cliente.post(f"/api/prendas/{p.id}/heredar", json={"vieja_id": "a"}).json()["usos"] == 120


def test_casas_y_vocabulario(cliente):
    assert cliente.get("/api/casas").json() == {"casas": ["Madrid", "Pueblo", "Playa"], "actual": "Madrid"}
    assert cliente.put("/api/casas/actual", json={"casa": "Pueblo"}).json()["actual"] == "Pueblo"
    r = cliente.put("/api/casas", json={"casas": [["Pueblo", "Campo"], ["Playa", "Playa"], ["Madrid", "Madrid"], [None, "Nueva"]]})
    assert r.json() == {"casas": ["Campo", "Playa", "Madrid", "Nueva"], "actual": "Campo"}
    v = cliente.get("/api/vocabulario").json()
    assert "balloon" in v["corte"] and v["tonos"]["crudo"]


def test_trabajos_con_error_y_reintento(cliente, ctx):
    pid = cliente.post("/api/altas", json={"texto": "4860/106/505"}).json()["prenda"]["id"]
    ctx.con.execute("UPDATE trabajos SET estado = 'error', error = 'se cayó'")
    t = cliente.get("/api/trabajos?estado=error").json()
    assert t[0]["error"] == "se cayó" and altas.situacion(ctx.con, pid).siguiente == "pedir_foto"
    assert cliente.post(f"/api/trabajos/{t[0]['id']}/reintentar").status_code == 204
    assert cliente.get("/api/trabajos?estado=error").json() == []


def test_web_estatica_y_rutas_de_la_app(ctx, tmp_path):
    (tmp_path / "index.html").write_text("<title>Closet</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.js").write_text("1")
    c = TestClient(crear_app(dataclasses.replace(ctx.ajustes, sin_acceso=True), web=tmp_path))
    assert "Closet" in c.get("/").text and "Closet" in c.get("/armario/3").text and c.get("/assets/a.js").text == "1"
    assert c.get("/api/nada").status_code == 404 and c.get("/assets/no.js").status_code == 404
    assert "root:" not in c.get("/..%2f..%2f..%2fetc/passwd").text


def test_dia_de_principio_a_fin(cliente, ctx, jpg):
    p = prendas.crear(ctx.con, {"nombre": "Balloon", "tipo": "pantalón"}, "usuario", estado="activa")
    enviar = lambda: cliente.post("/api/dias/foto", data={"clave": "d1"}, files={"foto": ("a.jpg", jpg, "image/jpeg")})
    o = enviar().json()
    assert o["estado"] == "por_confirmar" and enviar().json()["id"] == o["id"]
    r = cliente.post(f"/api/dias/{o['id']}/confirmar", json={"decisiones": [{"accion": "mia", "prenda_id": p.id}], "fecha": "2026-12-28", "ocasion": "clase"})
    assert r.status_code == 200 and (r.json()["fecha"], r.json()["prendas"]) == ("2026-12-28", [p.id])
    assert len(cliente.get("/api/dias?desde=2026-12-01&hasta=2026-12-31").json()) == 1
    assert cliente.get(f"/api/dias/{o['id']}").json()["ocasion"] == "clase"
    assert cliente.delete(f"/api/dias/{o['id']}").status_code == 204 and cliente.get(f"/api/dias/{o['id']}").status_code == 404


def test_outfits_por_la_api(cliente, ctx):
    ids = [prendas.crear(ctx.con, {"nombre": t, "tipo": t, "casa": "Madrid"}, "usuario", estado="activa").id for t in ("jersey", "vaquero", "botas")]
    assert cliente.get("/api/sugerencias").json() == {"outfits": [], "pensando": False, "aviso": None}
    assert cliente.post("/api/outfits/otro", json={"fijas": ids[:1]}).json()["prendas"] == ids
    assert cliente.put("/api/sugerencias/voto", json={"prendas": ids, "valor": "gusta"}).status_code == 204
    q = "&".join(f"prenda={i}" for i in ids)
    assert cliente.get(f"/api/outfits/mirar?{q}").json()["valor"] == "gusta"
    assert cliente.post("/api/dias", json={"prendas": ids}).json()["estado"] == "puesto"
    assert cliente.get(f"/api/outfits/mirar?{q}").json()["puesto"]
    assert cliente.post("/api/sugerencias/pensar").status_code == 202 and cliente.get("/api/sugerencias").json()["pensando"]
    assert cliente.put("/api/sugerencias/voto", json={"prendas": ids, "valor": "regular"}).status_code == 422


def test_la_foto_para_combinar_es_la_plana(cliente, ctx):
    from app import fotos
    p = prendas.crear(ctx.con, {"nombre": "x", "tipo": "jersey"}, "usuario", estado="activa")
    puesta = fotos.guardar(ctx.con, hacer_jpg(color="#111111"), "puesta", "tienda", p.id)
    prendas.anotar(ctx.con, p.id, {"foto_id": puesta.id})
    assert prendas.obtener(ctx.con, p.id).foto_outfit_id == puesta.id
    plana = fotos.guardar(ctx.con, hacer_jpg(color="#222222"), "plano", "ia", p.id)
    assert prendas.obtener(ctx.con, p.id).foto_outfit_id == plana.id and prendas.obtener(ctx.con, p.id).foto_id == puesta.id
    assert cliente.get(f"/api/fotos/{plana.id}/recorte").headers["content-type"] == "image/webp"
