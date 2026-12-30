"""Preseleccionar, sin IA, qué prendas mías pueden ser la de la foto."""
from .ia.base import Vista
from .prendas import Prenda, buscar
from .tono import distancia
from .vocabulario import TONOS

LEJOS = 40      # por mucho que engañe la luz, más distancia ya es otro color
SIN_MEDIR = 30
LUZ = 0.5       # en casa hay menos luz que en la foto de la tienda
MISMO_TIPO = 20
PARECIDOS = {"arriba": ("arriba", "capa"), "capa": ("capa", "arriba")}


def candidatas(con, vista: Vista, hexa: str | None, casa: str, max: int = 8) -> list[Prenda]:
    hexa = hexa or TONOS.get(vista.tono)
    papeles = PARECIDOS.get(vista.papel, (vista.papel,))
    posibles = [p for papel in papeles for estado in ("activa", "borrador") for p in buscar(con, papel=papel, estado=estado)]

    def orden(p: Prenda):
        if vista.visibilidad == "tapada":
            return p.tipo != vista.tipo, p.casa != casa, -p.usos, p.id
        d = distancia(hexa, p.tono_hex, LUZ) if hexa and p.tono_hex else SIN_MEDIR
        return d > LEJOS, p.casa != casa, int((d - (MISMO_TIPO if p.tipo == vista.tipo else 0)) // 10), -p.usos, p.id

    return sorted(posibles, key=orden)[:max]
