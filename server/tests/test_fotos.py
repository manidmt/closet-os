import io
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from PIL import Image

from app import fotos
from app.fotos import guardar, miniatura, para_ia, recortar

from .conftest import exif_con, hacer_jpg


def test_heic_girada_queda_derecha(con):
    f = guardar(con, hacer_jpg((400, 300), formato="HEIF", exif=exif_con(orientacion=6)), "dia", "mia")
    assert Image.open(miniatura(f, 320)).size == (300, 400)


def test_jpg_girada_queda_derecha(con):
    f = guardar(con, hacer_jpg((400, 300), exif=exif_con(orientacion=6)), "dia", "mia")
    assert Image.open(miniatura(f, 320)).size == (300, 400)


def test_miniatura_entera_sin_recortar(con):
    f = guardar(con, hacer_jpg((640, 1600)), "plano", "tienda")
    assert Image.open(miniatura(f, 320)).size == (320, 800)


def test_misma_clave_no_duplica(con, jpg):
    assert guardar(con, jpg, "dia", "mia", clave="k1").id == guardar(con, jpg, "dia", "mia", clave="k1").id


def test_para_ia_reduce_y_quita_exif(con):
    f = guardar(con, hacer_jpg((4000, 3000), exif=exif_con(gps=True)), "dia", "mia")
    im = Image.open(para_ia(f, tapar_cara=True))
    assert max(im.size) == 1536 and not im.getexif()


def test_la_original_se_conserva(con, jpg):
    f = guardar(con, jpg, "dia", "mia")
    para_ia(f, tapar_cara=True)
    assert f.ruta.read_bytes() == jpg


def test_tapa_la_cara_solo_si_se_pide(con, monkeypatch):
    monkeypatch.setattr(fotos, "_caras", lambda im: [(100, 50, 60, 80)])
    f = guardar(con, hacer_jpg((300, 400), "#ff0000"), "dia", "mia")
    zona = lambda ruta: np.asarray(Image.open(ruta).convert("RGB"))[60:120, 110:150].reshape(-1, 3)
    tapada = zona(para_ia(f, tapar_cara=True))
    assert tapada.std(axis=0).max() < 3 and abs(int(tapada[0][0]) - int(tapada[0][1])) < 6
    assert zona(para_ia(f, tapar_cara=False))[:, 0].min() > 240


def test_recorta_a_la_caja_con_margen(con):
    f = guardar(con, hacer_jpg((1000, 1000)), "dia", "mia")
    r = recortar(con, f.id, (20, 20, 60, 80), None)
    assert Image.open(r.ruta).size == (440, 640)     # 2 % de margen por lado
    assert (r.clase, r.procedencia) == ("puesta", "mia")


def test_caja_fuera_de_la_imagen_se_ajusta(con):
    f = guardar(con, hacer_jpg((100, 100)), "dia", "mia")
    assert Image.open(recortar(con, f.id, (-10, 0, 150, 100), None).ruta).size == (100, 100)


def test_algo_que_no_es_imagen_se_rechaza(con):
    with pytest.raises(ValueError, match="imagen"):
        guardar(con, b"<html>403</html>", "plano", "tienda")


def test_dos_pantallas_pidiendo_la_misma_miniatura_a_la_vez(con):
    f = guardar(con, hacer_jpg((640, 800)), "puesta", "tienda")
    juntos = threading.Barrier(2, timeout=5)

    def hacer(im, destino):
        im.save(destino, "WEBP")
        juntos.wait()  # las dos la tienen escrita antes de que ninguna la coloque

    with ThreadPoolExecutor(2) as hilos:
        rutas = [t.result() for t in [hilos.submit(fotos._derivada, f, "x.webp", hacer) for _ in range(2)]]
    assert rutas[0] == rutas[1] and Image.open(rutas[0]).size == (640, 800)
