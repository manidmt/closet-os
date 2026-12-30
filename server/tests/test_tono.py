import pytest
from PIL import Image, ImageDraw

from app.tono import distancia, medir, nombrar


def test_mide_la_prenda_y_no_el_fondo(tmp_path):
    im = Image.new("RGB", (400, 600), "#f4f4f4")
    ImageDraw.Draw(im).rectangle((120, 80, 280, 540), fill="#2b2f3a")
    im.save(tmp_path / "a.png")
    assert distancia(medir(tmp_path / "a.png", "plano"), "#2b2f3a") < 3


def test_prenda_blanca_sobre_fondo_claro(tmp_path):
    im = Image.new("RGB", (400, 600), "#e6e6e6")
    ImageDraw.Draw(im).rectangle((60, 60, 340, 540), fill="#fbfbf9")
    im.save(tmp_path / "a.png")
    assert distancia(medir(tmp_path / "a.png", "plano"), "#fbfbf9") < 2


def test_tejido_mide_toda_la_imagen(tmp_path):
    Image.new("RGB", (50, 50), "#6b4a2f").save(tmp_path / "a.png")
    assert distancia(medir(tmp_path / "a.png", "tejido"), "#6b4a2f") < 2


def test_muestra_de_tejido_con_margenes_blancos(tmp_path):     # así la sirve Mango: 1024x200 con la tela en el centro
    im = Image.new("RGB", (1024, 200), "#ffffff")
    ImageDraw.Draw(im).rectangle((412, 0, 611, 199), fill="#63493a")
    im.save(tmp_path / "a.png")
    assert distancia(medir(tmp_path / "a.png", "tejido"), "#63493a") < 2


def test_puesta_mide_el_centro_de_la_caja(tmp_path):
    im = Image.new("RGB", (400, 600), "#ffffff")
    ImageDraw.Draw(im).rectangle((100, 300, 300, 600), fill="#1f2a44")
    im.save(tmp_path / "a.png")
    assert distancia(medir(tmp_path / "a.png", "puesta", (25, 50, 75, 100)), "#1f2a44") < 3


@pytest.mark.parametrize("hex,nombre", [
    ("#f7f8f8", "blanco óptico"), ("#ece3cf", "crudo"), ("#1f2a44", "azul marino"),
    ("#1f4e5a", "azul petróleo"), ("#3a3a3c", "negro lavado"),
    ("#252525", "negro"), ("#272022", "marrón casi negro")])   # medidos en fotos reales de Mango
def test_nombra_tonos_cercanos(hex, nombre):
    assert nombrar(hex) == nombre


def test_un_azul_casi_negro_no_se_llama_negro():
    # Medidos en las fotos de Mango del color 56 (marino) y en un negro de verdad
    assert nombrar("#14151c").startswith("azul")
    assert nombrar("#2e2d35").startswith("azul")
    assert nombrar("#1c1b1d") == "negro"
    assert nombrar("#38383a") == "negro lavado"
    assert nombrar("#404347") == "antracita"


def test_la_ia_desempata_pero_no_contradice_lo_medido():
    assert nombrar("#d0bfb2") == "rosa palo" and nombrar("#d0bfb2", "beige") == "beige"  # pantalón topo de Massimo Dutti
    assert nombrar("#1e1e20", "blanco roto") == "negro"
    assert nombrar("#d0bfb2", "un color inventado") == "rosa palo"


def test_los_tonos_vaqueros_son_solo_para_vaqueros():
    assert nombrar("#36455c") != "vaquero oscuro"
    assert nombrar("#36455c", vaquero=True) == "vaquero oscuro"


def test_en_unas_rayas_mide_el_color_dominante_y_no_la_mezcla(tmp_path):
    im = Image.new("RGB", (400, 400), "white")
    d = ImageDraw.Draw(im)
    for y in range(80, 320, 12):
        d.rectangle((80, y, 320, y + 5), fill="#1e2943")
    im.save(tmp_path / "rayas.png")
    assert distancia(medir(tmp_path / "rayas.png", "puesta", (20, 20, 80, 80), "azul marino"), "#1e2943") < 8


def test_un_morado_apagado_no_es_gris_ni_un_azul_intenso_es_marino():
    assert nombrar("#5b4a5d") == "ciruela" and nombrar("#0d2757") == "azul tinta"
    assert nombrar("#55585c") == "gris marengo" and nombrar("#1e2943") == "azul marino"


def test_jaspeado_solo_si_se_ve():
    # El plumífero de Marc O'Polo, liso, en la sombra de casa
    assert nombrar("#98938e", "hueso") != "gris jaspeado"
    assert nombrar("#979596", "gris jaspeado") == "gris jaspeado"
