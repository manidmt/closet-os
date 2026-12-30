"""Mango: las fotos se piden por referencia, color y vista. Una combinación que no existe responde 403."""
import sys
import time

from ..fotos import Clase
from .ficha import FichaTienda
from .red import existe

COLORES = ["99", "56", "05", "30", "32", "01", "02", "07", "08", "09", "43", "50", "52", "70", "75", "80", "85", "92", "95"]
# La 002 es la que mejor enseña la prenda; la 020 es la muestra de tejido
VISTAS: list[tuple[str, Clase]] = [("002", "puesta"), ("001", "puesta"), ("003", "puesta"), ("004", "puesta"), ("007", "puesta"), ("008", "puesta"), ("020", "tejido")]
PAUSA = 0.2


def foto(ref: str, color: str, vista: str = "002") -> str:
    return f"https://media.mango.com/is/image/punto/{ref}-{color}-{vista}?wid={200 if vista == '020' else 1024}"


def _existe(url: str) -> bool:
    time.sleep(PAUSA)
    return existe(url)


def colores(ref: str) -> list[str]:
    return [c for c in COLORES if _existe(foto(ref, c))]


def ficha(ref: str, color: str) -> FichaTienda:
    return FichaTienda("Mango", ref, color, fotos=[(foto(ref, color, v), clase) for v, clase in VISTAS if _existe(foto(ref, color, v))])


if __name__ == "__main__":
    print(ficha(*sys.argv[1:3]) if len(sys.argv) > 2 else colores(sys.argv[1]))
