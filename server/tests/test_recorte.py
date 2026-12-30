import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from app import fotos
from app.recorte import recortar_fondo

from .conftest import hacer_jpg, prenda_sobre_fondo


def foto(color, fondo=(232, 232, 233), sombra=True) -> Image.Image:
    im = Image.new("RGB", (400, 500), fondo)
    if sombra:
        capa = Image.new("L", im.size, 0)
        ImageDraw.Draw(capa).rectangle((110, 420, 300, 432), fill=60)
        im = Image.composite(Image.new("RGB", im.size, "#808080"), im, capa.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(im).rectangle((100, 80, 299, 419), fill=color)
    return im


@pytest.mark.parametrize("color", ["#1a1a1c", "#bc071d", "#f8f9fa", "#d9dfe6"])   # las dos últimas, casi como el fondo
def test_deja_la_prenda_sola(color):
    r = recortar_fondo(foto(color, sombra=color[1] in "1b"))
    assert r.mode == "RGBA" and abs(r.width - 200) < 14 and abs(r.height - 340) < 18
    alfa = np.asarray(r)[:, :, 3]
    assert alfa[r.height // 2, r.width // 2] == 255 and (alfa > 128).mean() > 0.93


def test_las_rayas_claras_no_se_agujerean():
    im = foto("#283247", fondo=(244, 244, 244), sombra=False)
    d = ImageDraw.Draw(im)
    for y in range(90, 410, 12):
        d.rectangle((100, y, 299, y + 3), fill="#ececee")
    alfa = np.asarray(recortar_fondo(im))[:, :, 3]
    assert (alfa > 128).mean() > 0.9


def test_sin_fondo_que_quitar_devuelve_la_foto(con):
    liso = fotos.guardar(con, hacer_jpg((300, 400)), "puesta", "mia")
    assert Image.open(fotos.recorte(liso)).size == (300, 400)
    con_fondo = fotos.guardar(con, prenda_sobre_fondo("#bc071d"), "plano", "tienda")
    assert Image.open(fotos.recorte(con_fondo)).width < 200


def test_blanca_sobre_gris_con_sombra_al_lado():
    im = foto("#fafafa", fondo=(228, 228, 228), sombra=False)
    ImageDraw.Draw(im).rectangle((78, 120, 99, 440), fill="#b4b4b4")      # la sombra, pegada a la manga
    ImageDraw.Draw(im).rectangle((180, 200, 220, 419), fill="#dcdee3")    # un pliegue del gris del fondo
    r = recortar_fondo(im)
    assert abs(r.width - 200) < 10 and abs(r.height - 340) < 10
    assert (np.asarray(r)[:, :, 3] > 128).mean() > 0.93


def test_la_sombra_puede_coger_un_poco_del_color_de_la_prenda():
    im = foto("#4e1c26", fondo=(228, 228, 228), sombra=False)
    ImageDraw.Draw(im).rectangle((78, 120, 99, 440), fill="#c5c3c3")      # el reflejo del cuero la vuelve algo cálida
    r = recortar_fondo(im)
    assert abs(r.width - 200) < 10 and abs(r.height - 340) < 10
