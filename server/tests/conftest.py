import io
import os
from dataclasses import replace
from datetime import date, datetime

import pillow_heif
import pytest
from PIL import Image, ImageDraw

os.environ["CLOSET_CASAS"] = "Madrid, Pueblo, Playa"  # antes de abrir ninguna base

from app import altas, db, fotos, ideas, outfits, sugerencias  # noqa: F401 (registran HEIC y los trabajos)
from app.config import Ajustes
from app.ia.base import Analisis, Mirado
from app.trabajador import Contexto, procesar_uno


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOSET_DATOS", str(tmp_path / "data"))
    c = db.conectar(tmp_path / "data" / "closet.db")
    yield c
    c.close()


def hacer_jpg(tamano=(300, 400), color="#556b2f", formato="JPEG", exif=None) -> bytes:
    b = io.BytesIO()
    im = Image.new("RGB", tamano, color)
    if formato == "HEIF":  # con caja de rotación, como lo escribe un iPhone
        pillow_heif.from_pillow(im).save(b, exif=exif.tobytes() if exif is not None else None)
    else:
        im.save(b, formato, **({"exif": exif} if exif is not None else {}))
    return b.getvalue()


def exif_con(orientacion=None, cuando: date | None = None, gps=False) -> Image.Exif:
    e = Image.Exif()
    if orientacion:
        e[0x0112] = orientacion
    if cuando:
        e.get_ifd(0x8769)[0x9003] = cuando.strftime("%Y:%m:%d 21:30:00")
    if gps:
        e.get_ifd(0x8825)[1] = "N"
    return e


@pytest.fixture
def jpg():
    return hacer_jpg()


class IAFalsa:
    """Doble del motor: responde lo que se le prepare y apunta lo que se le pide."""

    def __init__(self):
        self.analisis = {}          # modo -> Analisis
        self.fichas = {}            # referencia -> FichaTienda
        self.veredictos = []
        self.propuestas = []
        self.productos = []
        self.miradas = None         # None: todo encaja y está solo
        self.llamadas = []
        self.error = None

    def _apuntar(self, *que):
        self.llamadas.append(que)
        if self.error:
            raise self.error

    def analizar(self, foto, modo):
        self._apuntar("analizar", foto, modo)
        return self.analisis.get(modo) or Analisis([])

    def emparejar(self, dia, vista, candidatas):
        self._apuntar("emparejar", vista.tipo, [pid for pid, _ in candidatas])
        return self.veredictos.pop(0)

    def generar_plano(self, fotos, descripcion, salida):
        self._apuntar("plano", descripcion, len(fotos))
        Image.new("RGB", (30, 40), "#ff00ff").save(salida)

    def combinar(self, prendas, hoja, evitar, gustan):
        self._apuntar("combinar", len(prendas), evitar, gustan)
        return self.propuestas

    def buscar_ficha(self, ref, pista=None):
        self._apuntar("ficha", ref.ref, ref.color, *([pista] if pista else []))
        return self.fichas.get(ref.ref)

    def buscar_productos(self, que, marcas, evitar, cerradas):
        self._apuntar("productos", que, marcas, evitar, cerradas)
        return [replace(p) for p in self.productos]

    def mirar_productos(self, hoja, que, cuantos):
        self._apuntar("mirar", que, cuantos)
        return [Mirado(n, *((True, True) if self.miradas is None else self.miradas[n - 1])) for n in range(1, cuantos + 1)]


@pytest.fixture
def ctx(con):
    ajustes = Ajustes(datos=db.carpeta(con), automarcar=True, tapar_cara=False, sin_acceso=False, cf_dominio="", cf_aud="", emails=frozenset())
    return Contexto(con=con, ajustes=ajustes, ia=IAFalsa(), navegador=None)


def vaciar(ctx, desde=datetime(2026, 12, 30, 10)):
    """Ejecuta todo lo que haya en la cola, sin esperar a reintentos."""
    while procesar_uno(ctx, desde):
        pass


def prenda_sobre_fondo(color, tamano=(300, 400)) -> bytes:
    im = Image.new("RGB", tamano, "#f2f2f2")
    ImageDraw.Draw(im).rectangle((tamano[0] * .25, tamano[1] * .2, tamano[0] * .75, tamano[1] * .9), fill=color)
    b = io.BytesIO()
    im.save(b, "JPEG", quality=95)
    return b.getvalue()
