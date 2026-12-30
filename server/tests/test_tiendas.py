import io
import json
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.tiendas import mango, pagina, red
from app.tiendas.ficha import Referencia, TiendaBloquea, corte_en_texto, leer_referencia
from app.tiendas.pagina import PaginaCruda, desde_html, interpretar
from app.tiendas.zara import enlace_busqueda

DATOS = Path(__file__).parent / "datos"
URL_MANGO = "https://shop.mango.com/es/es/p/hombre/pantalones/chinos/pantalon-prato-chino-cropped-tappered/47021359/32/00"


@pytest.fixture
def pagina_zara():
    return PaginaCruda(**json.loads((DATOS / "zara_4860106.json").read_text()))


@pytest.mark.parametrize("texto,esperado", [
    ("4860/106", ("Zara", "4860/106", None)), ("REF 4860/106/505", ("Zara", "4860/106", "505")), ("ref. 4860 / 106 / 505 T.42", ("Zara", "4860/106", "505")),
    ("04860106", ("Zara", "4860/106", None)), ("04860106505", ("Zara", "4860/106", "505")), ("87070616", ("Mango", "87070616", None)), ("8707 0616-56", ("Mango", "87070616", "56")), ("REF. 87070616 56", ("Mango", "87070616", "56"))])
def test_lee_referencias(texto, esperado):
    assert leer_referencia(texto) == (esperado and Referencia(*esperado))


@pytest.mark.parametrize("texto,esperado", [
    ("Pull&Bear 7232/542", ("Pull&Bear", "7232/542", None)), ("pull and bear 7232/542/401", ("Pull&Bear", "7232/542", "401")), ("Massimo Dutti ref 3701/525", ("Massimo Dutti", "3701/525", None)),
    ("REF 001004913601151005", ("El Corte Inglés", "001004913601151", None)), ("001004913601151", ("El Corte Inglés", "001004913601151", None))])
def test_lee_referencias_de_otras_tiendas(texto, esperado):
    assert leer_referencia(texto) == Referencia(*esperado)


@pytest.mark.parametrize("texto", ["pantalón negro", "", "612345678", "12/12/2026"])
def test_texto_sin_referencia_es_none(texto):
    assert leer_referencia(texto) is None


def test_enlace_zara():
    assert enlace_busqueda("4860/106") == "https://www.zara.com/es/es/search?searchTerm=4860%2F106&section=MAN"


@pytest.mark.parametrize("texto,corte", [
    ("Pantalón balloon fit estructura", "balloon"), ("Camiseta oversize", "oversize"), ("Slim fit. Diseño crop.", "slim"), ("Camiseta boxy fit", "boxy"),
    ("Pantalón wide leg", "ancho"), ("Vaquero straight fit", "recto"), ("Relaxed fit", "relajado"), ("Jersey de lana", None)])
def test_corte_en_el_texto_de_la_tienda(texto, corte):
    assert corte_en_texto(texto) == corte


def test_interpreta_mango():
    f = interpretar(desde_html(URL_MANGO, (DATOS / "mango_47021359.html").read_text(), ""))
    assert (f.marca, f.referencia, f.codigo_color, f.nombre, f.precio) == ("Mango", "47021359", "32", "Pantalón Prato chino cropped tappered", 35.99)
    assert f.composicion == "98% algodón orgánico (OCS), 2% elastano"
    assert f.enlace == URL_MANGO and "Slim fit" in f.descripcion


def test_interpreta_zara(pagina_zara):
    f = interpretar(pagina_zara)
    assert (f.marca, f.referencia, f.codigo_color, f.nombre, f.precio) == ("Zara", "4860/106", "505", "Pantalón balloon fit estructura", 29.95)
    assert f.composicion == "98% algodón, 2% elastano"
    assert f.fotos[0][1] == "plano" and "-e1" in f.fotos[0][0] and len(f.fotos) == 3


def test_interpreta_pull_and_bear_desde_el_marcador():
    base = "https://static.pullandbear.net/assets/public/a/b"
    f = interpretar(PaginaCruda("https://www.pullandbear.com/es/camiseta-stwd-l07232542?colorId=401", [], {"og:title": "Camiseta STWD"}, "",
                                [f"{base}/07232542401-a1/07232542401-a1.jpg?w=4000", f"{base}/07232542800-a1/07232542800-a1.jpg", "https://otra.com/07232542401-a1.jpg"]))
    assert (f.marca, f.referencia, f.codigo_color) == ("Pull&Bear", "7232/542", "401")
    assert f.fotos == [(f"{base}/07232542401-a1/07232542401-a1.jpg?w=1500", "puesta")]


def test_interpreta_el_corte_ingles_desde_el_marcador():
    dam = "https://dam.elcorteingles.es/producto/www-001004913601151"
    f = interpretar(PaginaCruda("https://www.elcorteingles.es/moda-hombre/A58110280-jersey/", [], {"og:title": "Jersey"}, "100 % Algodón", [f"{dam}-01.jpg", f"{dam}-00.jpg", f"{dam}-s1.jpg", f"{dam}-s0.jpg"]))
    assert (f.marca, f.referencia, f.codigo_color) == ("El Corte Inglés", "001004913601151", None)
    assert f.fotos == [(f"{dam}-s0.jpg", "plano"), (f"{dam}-00.jpg", "puesta"), (f"{dam}-01.jpg", "puesta"), (f"{dam}-s1.jpg", "tejido")]


def test_interpreta_otra_tienda():
    ld = {"@graph": [{"@type": "BreadcrumbList"}, {"@type": ["Product"], "name": "Oxford Shirt", "brand": "Uniqlo", "sku": "E123", "image": "https://img.uniqlo.com/a.jpg", "offers": [{"price": "39.90"}]}]}
    f = interpretar(PaginaCruda("https://www.uniqlo.com/es/x", ["{roto", json.dumps(ld)], {}, "Cuerpo: 100% algodón. Lavar a máquina", []))
    assert (f.marca, f.nombre, f.referencia, f.precio, f.composicion) == ("Uniqlo", "Oxford Shirt", "E123", 39.9, "100% algodón")
    assert f.fotos == [("https://img.uniqlo.com/a.jpg", "puesta")]


def test_pagina_sin_producto_usa_metas():
    f = interpretar(PaginaCruda("https://tienda.com/x", [], {"og:title": "Jersey", "og:image": "https://tienda.com/a.jpg", "og:site_name": "Tienda"}, "", []))
    assert (f.nombre, f.marca, f.fotos) == ("Jersey", "Tienda", [("https://tienda.com/a.jpg", "puesta")])


class NavegadorFalso:
    def __init__(self, estado):
        self.estado, self.visitas = estado, 0

    def visitar(self, url):
        self.visitas += 1
        return self.estado, "<html></html>", "", url


@pytest.mark.parametrize("estado", [401, 403, 429])
def test_bloqueo_no_reintenta(monkeypatch, estado):
    monkeypatch.setattr(red, "comprobar_publica", lambda url: None)
    n = NavegadorFalso(estado)
    with pytest.raises(TiendaBloquea):
        pagina.abrir("https://tienda.com/x", n)
    assert n.visitas == 1


@pytest.mark.parametrize("url", ["https://www.zara.com/es/es/x-p04860106.html", "https://www.pullandbear.com/es/x-l07232542", "https://www.massimodutti.com/es/x-l03701525", "https://www.elcorteingles.es/moda-hombre/A1-x/"])
def test_tiendas_que_bloquean_no_se_visitan(url):
    n = NavegadorFalso(200)
    with pytest.raises(TiendaBloquea):
        pagina.abrir(url, n)
    assert n.visitas == 0


def jpg():
    b = io.BytesIO()
    Image.new("RGB", (10, 10)).save(b, "JPEG")
    return b.getvalue()


@pytest.fixture
def http_falso(monkeypatch):
    rutas, pedidas = {}, []

    def responder(peticion):
        pedidas.append(str(peticion.url))
        return rutas.get(str(peticion.url).split("?")[0], httpx.Response(403))
    monkeypatch.setattr(red, "_transporte", lambda: httpx.MockTransport(responder))
    monkeypatch.setattr(red, "_ips", lambda host: ["93.184.216.34"] if not host.startswith("interno") else ["192.168.1.10"])
    monkeypatch.setattr(mango, "PAUSA", 0)
    return rutas, pedidas


def test_fotos_de_mango_solo_las_que_existen(http_falso):
    rutas, _ = http_falso
    base = "https://media.mango.com/is/image/punto/87070616-56-"
    for v in ("001", "002", "020"):
        rutas[base + v] = httpx.Response(200, headers={"content-type": "image/jpeg"})
    f = mango.ficha("87070616", "56")
    assert f.fotos == [(base + "002?wid=1024", "puesta"), (base + "001?wid=1024", "puesta"), (base + "020?wid=200", "tejido")]


def test_colores_de_mango(http_falso):
    rutas, _ = http_falso
    for c in ("99", "05"):
        rutas[f"https://media.mango.com/is/image/punto/87070616-{c}-002"] = httpx.Response(200, headers={"content-type": "image/jpeg"})
    assert mango.colores("87070616") == ["99", "05"]


@pytest.mark.parametrize("url", ["http://a.com/x.jpg", "https://127.0.0.1/x.jpg", "https://192.168.1.10/x.jpg", "https://[::1]/x.jpg", "file:///etc/passwd", "https://interno.com/x.jpg"])
def test_no_descarga_de_la_red_local(http_falso, url):
    with pytest.raises(ValueError):
        red.descargar_imagen(url)
    assert http_falso[1] == []


def test_redireccion_a_la_red_local_se_corta(http_falso):
    http_falso[0]["https://a.com/x.jpg"] = httpx.Response(302, headers={"location": "https://interno.com/x.jpg"})
    with pytest.raises(ValueError):
        red.descargar_imagen("https://a.com/x.jpg")
    assert len(http_falso[1]) == 1


def test_descarga_y_limites(http_falso, monkeypatch):
    http_falso[0]["https://a.com/x.jpg"] = httpx.Response(200, content=jpg())
    assert red.descargar_imagen("https://a.com/x.jpg") == jpg()
    monkeypatch.setattr(red, "MAXIMO", 100)
    with pytest.raises(ValueError, match="grande"):
        red.descargar_imagen("https://a.com/x.jpg")
