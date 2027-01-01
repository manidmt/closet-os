"""Fotos en disco: original intacta, miniaturas y versión reducida para enviar a la IA."""
import hashlib
import io
import sqlite3
import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
import pillow_heif
from PIL import Image, ImageDraw, ImageOps

from .db import carpeta
from .recorte import recortar_fondo

pillow_heif.register_heif_opener()
cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)

Clase = Literal["plano", "puesta", "tejido", "etiqueta", "dia", "look"]
Procedencia = Literal["tienda", "mia", "ia"]
Caja = tuple[float, float, float, float]  # izquierda, arriba, derecha, abajo, en 0-100
LADO_IA = 1536
MARGEN = 2
_UN_RECORTE = threading.Lock()
_YUNET = str(Path(__file__).parent / "modelos" / "face_detection_yunet_2023mar.onnx")
_EXTENSION = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "HEIF": ".heic", "GIF": ".gif", "MPO": ".jpg"}


@dataclass
class Foto:
    id: int
    prenda_id: int | None
    clase: str
    procedencia: str
    ruta: Path


def _foto(con, fila: sqlite3.Row) -> Foto:
    return Foto(fila["id"], fila["prenda_id"], fila["clase"], fila["procedencia"], carpeta(con) / "fotos" / fila["fichero"])


def obtener(con, foto_id: int) -> Foto:
    fila = con.execute("SELECT * FROM fotos WHERE id = ?", (foto_id,)).fetchone()
    if not fila:
        raise LookupError(f"No existe la foto {foto_id}")
    return _foto(con, fila)


def de_prenda(con, prenda_id: int) -> list[Foto]:
    return [_foto(con, f) for f in con.execute("SELECT * FROM fotos WHERE prenda_id = ? ORDER BY id", (prenda_id,))]


def abrir(ruta: Path) -> Image.Image:
    """Imagen derecha y en RGB, con las transparencias sobre blanco."""
    im = ImageOps.exif_transpose(Image.open(ruta))
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fondo = Image.new("RGBA", im.size, "white")
        im = Image.alpha_composite(fondo, im)
    im = im.convert("RGB")
    im.getexif().clear()
    im.info.clear()
    return im


def huella(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()[:32]


def guardar(con, contenido: bytes, clase: Clase, procedencia: Procedencia, prenda_id: int | None = None, clave: str | None = None) -> Foto:
    if clave and (fila := con.execute("SELECT * FROM fotos WHERE clave = ?", (clave,)).fetchone()):
        return _foto(con, fila)
    try:
        with Image.open(io.BytesIO(contenido)) as im:
            extension = _EXTENSION[im.format]
            im.verify()
    except Exception as e:
        raise ValueError("El fichero no es una imagen que se pueda leer") from e
    fichero = huella(contenido) + extension
    destino = carpeta(con) / "fotos" / fichero
    if not destino.exists():
        destino.parent.mkdir(exist_ok=True)
        provisional = destino.with_suffix(".tmp")
        provisional.write_bytes(contenido)
        provisional.replace(destino)
    con.execute("INSERT INTO fotos (prenda_id, clase, procedencia, fichero, clave) VALUES (?, ?, ?, ?, ?) ON CONFLICT(clave) DO NOTHING",
                (prenda_id, clase, procedencia, fichero, clave))
    donde, valor = ("clave = ?", clave) if clave else ("id = last_insert_rowid()", None)
    return _foto(con, con.execute(f"SELECT * FROM fotos WHERE {donde}", (valor,) if clave else ()).fetchone())


def borrar(con, foto_id: int) -> None:
    foto = obtener(con, foto_id)
    con.execute("DELETE FROM fotos WHERE id = ?", (foto_id,))
    if not con.execute("SELECT 1 FROM fotos WHERE fichero = ?", (foto.ruta.name,)).fetchone():
        foto.ruta.unlink(missing_ok=True)
        for derivada in (foto.ruta.parent.parent / "derivadas").glob(f"{foto.ruta.stem}-*"):
            derivada.unlink(missing_ok=True)


def fecha(contenido: bytes) -> date | None:
    """Cuándo se hizo la foto, según la propia foto."""
    try:
        with Image.open(io.BytesIO(contenido)) as im:
            exif = im.getexif()
            texto = exif.get_ifd(0x8769).get(0x9003) or exif.get(0x0132)
        return datetime.strptime(str(texto)[:10], "%Y:%m:%d").date()
    except Exception:
        return None


def recortar(con, foto_id: int, caja: Caja, prenda_id: int | None, procedencia: Procedencia | None = None, clave: str | None = None) -> Foto:
    origen = obtener(con, foto_id)
    im = abrir(origen.ruta)
    izq, arr, der, aba = (min(100, max(0, v + d)) for v, d in zip(caja, (-MARGEN, -MARGEN, MARGEN, MARGEN)))
    if der - izq < 1 or aba - arr < 1:
        izq, arr, der, aba = 0, 0, 100, 100
    w, h = im.size
    b = io.BytesIO()
    im.crop((round(izq * w / 100), round(arr * h / 100), round(der * w / 100), round(aba * h / 100))).save(b, "JPEG", quality=92)
    return guardar(con, b.getvalue(), "puesta", procedencia or origen.procedencia, prenda_id, clave)


def _derivada(foto: Foto, nombre: str, hacer) -> Path:
    destino = foto.ruta.parent.parent / "derivadas" / f"{foto.ruta.stem}-{nombre}"
    if not destino.exists():
        destino.parent.mkdir(exist_ok=True)
        provisional = destino.with_name(f"tmp-{uuid.uuid4().hex}-{destino.name}")  # dos pantallas pueden pedirla a la vez
        hacer(abrir(foto.ruta), provisional)
        provisional.replace(destino)
    return destino


def miniatura(foto: Foto, ancho: Literal[320, 960]) -> Path:
    def hacer(im: Image.Image, destino: Path) -> None:
        im.thumbnail((ancho, 100_000))
        im.save(destino, "WEBP", quality=82)

    return _derivada(foto, f"{ancho}.webp", hacer)


def recorte(foto: Foto, lado: Literal[640, 1280] = 640) -> Path:
    """La prenda sin fondo, o la foto tal cual si no se puede quitar. Si cambia el recorte, sube el número aquí y en `urlRecorte`."""
    def hacer(im: Image.Image, destino: Path) -> None:
        sola = recortar_fondo(im, lado)
        if sola is None:
            sola = im
            sola.thumbnail((lado, lado))
        sola.save(destino, "WEBP", quality=85)

    with _UN_RECORTE:  # al abrir los outfits se piden todos a la vez, y cada uno ocupa un núcleo medio segundo
        return _derivada(foto, f"recorte2-{lado}.webp", hacer)


def _caras(im: Image.Image) -> list[tuple[int, int, int, int]]:
    detector = cv2.FaceDetectorYN.create(_YUNET, "", im.size, 0.6)
    _, caras = detector.detect(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR))
    return [] if caras is None else [tuple(int(v) for v in c[:4]) for c in caras]


def para_ia(foto: Foto, tapar_cara: bool) -> Path:
    def hacer(im: Image.Image, destino: Path) -> None:
        im.thumbnail((LADO_IA, LADO_IA), Image.LANCZOS)
        if tapar_cara:
            dibujo = ImageDraw.Draw(im)
            for x, y, w, h in _caras(im):
                dibujo.rectangle((x - w * 0.1, y - h * 0.1, x + w * 1.1, y + h * 1.05), fill="#808080")
        im.save(destino, "JPEG", quality=88)

    return _derivada(foto, f"ia{'-sincara' if tapar_cara else ''}.jpg", hacer)
