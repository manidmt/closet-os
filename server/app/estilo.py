"""Sentido común al combinar, sin IA: qué chirría en un outfit y por qué."""
from dataclasses import dataclass
from itertools import combinations

from .prendas import Prenda
from .tono import color

DE_COLOR = 22      # por debajo de esta viveza, la prenda hace de neutro
DE_ROSADO = 10     # rosas y morados se notan aunque sean apagados: un ciruela no es un neutro
FUERTE = 35
OTRO_MATIZ = 25    # grados de diferencia para no ser «el mismo color»
SALTO_FORMAL = 3


@dataclass
class Pega:
    texto: str
    grave: bool


def _nombre(p: Prenda) -> str:
    return p.nombre or p.tipo or "una prenda"


def _viveza_y_matiz(p: Prenda) -> tuple[float, float] | None:
    """Solo si es una prenda de color. Vaqueros, marinos y marrones combinan como neutros."""
    if not p.tono_hex or "vaquer" in f"{p.tipo} {p.tejido}":
        return None
    luz, viveza, matiz = color(p.tono_hex)
    marron, marino = 40 <= matiz <= 100 and luz < 65, 230 <= matiz <= 315 and luz < 30
    minimo = DE_ROSADO if matiz >= 315 or matiz <= 20 else DE_COLOR
    return None if viveza < minimo or marron or marino else (viveza, matiz)


def _con_el_frio(temporadas: list[str]) -> set[str]:
    """Lo de otoño va debajo de lo de invierno."""
    return {*temporadas, "otoño"} if "invierno" in temporadas else set(temporadas)


def avisos(prendas: list[Prenda]) -> list[Pega]:
    """Lo grave primero. Un dato que falta no cuenta en contra."""
    r: list[Pega] = []
    de_color = [(p, c) for p in prendas if (c := _viveza_y_matiz(p))]
    for (a, (va, ma)), (b, (vb, mb)) in combinations(de_color, 2):
        if max(va, vb) >= FUERTE and min(abs(ma - mb), 360 - abs(ma - mb)) > OTRO_MATIZ:
            r.append(Pega(f"Los colores se pelean: {_nombre(a)} y {_nombre(b)}", True))
    con_formal = [p for p in prendas if p.formalidad]
    if con_formal:
        menos, mas = min(con_formal, key=lambda p: p.formalidad), max(con_formal, key=lambda p: p.formalidad)
        if mas.formalidad - menos.formalidad >= SALTO_FORMAL:
            r.append(Pega(f"{_nombre(menos)} es muy de deporte para {_nombre(mas)}", True))
    for a, b in combinations([p for p in prendas if p.temporadas], 2):
        if not _con_el_frio(a.temporadas) & _con_el_frio(b.temporadas):
            r.append(Pega(f"No son del mismo tiempo: {_nombre(a)} ({', '.join(a.temporadas)}) y {_nombre(b)} ({', '.join(b.temporadas)})", True))
    gordas = [p for p in prendas if p.grosor == "grueso" and p.papel in ("capa", "arriba")]
    if len(gordas) > 1:
        r.append(Pega(f"Vas a ir muy abultado: {' y '.join(map(_nombre, gordas))} son gruesas", False))
    if len(de_color) > 2 and not r:
        r.append(Pega("Son muchos colores a la vez", False))
    return sorted(r, key=lambda p: not p.grave)
