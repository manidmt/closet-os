import io
from datetime import date

import pillow_heif
import pytest
from PIL import Image

from app import db, fotos  # noqa: F401 (registra HEIC)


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
        pillow_heif.from_pillow(im).save(b, exif=exif.tobytes() if exif else None)
    else:
        im.save(b, formato, **({"exif": exif} if exif else {}))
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
