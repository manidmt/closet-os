"""Elegir qué ponerse un día, sin IA: frío, lluvia, época, lo que gusta y lo que se ha llevado hace poco.

Cada opción tiene un coste y gana la más barata. Lo que de verdad no se debería hacer es una «pega»: se evita si se puede y, si no, se dice.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from typing import Iterable
from zlib import crc32

from .estilo import avisos
from .prendas import Prenda
from .sugerencias import _VALE, OBLIGATORIOS, clave_de, colocadas, combinaciones, estacion, ids_de
from .tiempo import DiaTiempo

PEGAS = {
    "ante": "Puede llover y aquí solo tienes calzado de ante",
    "lluvia": "Llueve y no tienes aquí nada que aguante el agua",
    "frio": "Vas a pasar frío: no hay nada que abrigue más",
    "calor": "Vas a pasar calor: no hay nada más ligero",
    "temporada": "Hay algo que no es de esta época",
    "repite_arriba": "Repites la parte de arriba de un día para otro",
    "repite_abajo": "Repites pantalón de un día para otro",
    "repite_outfit": "Repites outfit esta semana",
    "chirria": "Hay algo que no pega",
}
COSTE_PEGA = {"temporada": 60, "ante": 90, "frio": 50, "calor": 50, "lluvia": 25}  # las demás, 40
CERCA = 7                                                     # días en los que se nota que una prenda se repite
REPETIR = {"arriba": 10, "abajo": 5, "calzado": 3, "capa": 0.5}  # partido por los días que hace
TOPE = {"arriba": 16, "abajo": 8, "calzado": 7, "capa": 7}    # con mucha ropa, solo compiten las mejores de cada zona
TIPICA = (6, 7, 10, 12, 17, 23, 27, 27, 21, 15, 9, 6)         # sensación por meses en el centro de España, si no se sabe el tiempo
_ABRIGO = {"plumífero": 4.5, "abrigo": 4, "cazadora": 3, "gabardina": 3, "sobrecamisa": 2, "americana": 2, "cárdigan": 2, "chaleco": 1.5,
           "jersey": 3, "sudadera": 3, "camisa": 1.5, "polo": 1, "camiseta": 1, "camiseta de tirantes": 0.5,
           "pantalón corto": 0, "bañador": 0, "botas": 0.5, "sandalias": -0.5}


@dataclass(frozen=True)
class Dia:
    fecha: date
    tiempo: DiaTiempo | None
    entre: dict[int, Prenda] = field(hash=False)  # la ropa que hay a mano


@dataclass(frozen=True)
class Eleccion:
    prendas: list[int]
    pegas: set[str]
    coste: float = 0


Usados = dict[date, list[list[int]]]  # lo que se ha llevado o se va a llevar cada día


def _dice(p: Prenda, palabras: str) -> bool:
    return bool(re.search(rf"\b({palabras})\b", f"{p.nombre} {p.tejido} {p.composicion}".lower()))


def de_ante(p: Prenda) -> bool:
    return p.papel in ("calzado", "capa") and _dice(p, "ante|serraje|nobuk|nubuck")


def aguanta_agua(p: Prenda) -> bool:
    return p.papel == "capa" and not de_ante(p) and (p.tipo in ("gabardina", "plumífero") or p.tejido in ("técnico", "nailon") or _dice(p, "parka|impermeable|chubasquero|cortavientos|softshell|gore"))


def abrigo(p: Prenda) -> float:
    """Cuánto abriga. Una camiseta es 1; un plumífero gordo, 5 y medio."""
    base = _ABRIGO.get(p.tipo or "", {"capa": 3, "arriba": 2, "abajo": 1}.get(p.papel or "", 0))
    if p.papel == "arriba" and _dice(p, "manga larga|cuello vuelto"):
        base += 0.5
    if p.tipo == "cazadora" and _dice(p, "cortavientos|chubasquero|impermeable|softshell"):
        base = 1.5  # para el viento o el agua: abriga lo que una camisa
    return base + (0 if p.papel == "calzado" or not base else {"fino": -0.5, "grueso": 1}.get(p.grosor or "", 0))


def hace_falta(sensacion: float) -> float:
    """El abrigo que pide un día: 2 en camiseta y pantalón, 7 con jersey y cazadora, 9 y medio con todo."""
    return min(9.5, 2 + max(0, 22 - sensacion) * 0.4)


def abrigo_de_noche(minima: int | None) -> float:
    """El que hay que llevar encima para la mínima, por suave que sea el mediodía: una cazadora con 5° y uno gordo si hiela."""
    return 0 if minima is None or minima > 5 else 3 if minima > 0 else 4


def _estaciones(d: Dia, sensacion: float) -> set[str]:
    if d.tiempo and (sensacion <= 11 or sensacion >= 24):
        return _VALE["invierno" if sensacion <= 11 else "verano"]
    de_fecha = estacion(d.fecha)
    return _VALE[de_fecha] | (_VALE[{"invierno": "otoño", "verano": "primavera"}.get(de_fecha, de_fecha)] if d.tiempo else set())


def _base(ids: Iterable[int], d: Dia) -> frozenset[int]:
    """El outfit sin el abrigo: cambiar solo de abrigo no es cambiar de outfit."""
    return frozenset(i for i in ids if (p := d.entre.get(i)) and p.papel in OBLIGATORIOS)


def _peleadas(prendas: list[Prenda]) -> set[tuple[int, int]]:
    """Las parejas que no pueden ir juntas. Lo grave de `avisos` siempre es cosa de dos."""
    return {par for a, b in combinations(prendas, 2) if a.papel != b.papel and any(x.grave for x in avisos([a, b])) for par in ((a.id, b.id), (b.id, a.id))}


def cuantos(prendas: list[Prenda]) -> int:
    """Outfits distintos que salen de esa ropa, sin contar los que solo cambian de abrigo."""
    malas = _peleadas([p for p in prendas if p.papel in OBLIGATORIOS])
    arriba, abajo, calzado = ([p.id for p in prendas if p.papel == z] for z in OBLIGATORIOS)
    return sum((a, b) not in malas and (a, c) not in malas and (b, c) not in malas for a in arriba for b in abajo for c in calzado)


def versatilidad(prendas: list[Prenda]) -> dict[int, float]:
    """De 0 a 1, con cuánto de lo demás combina cada prenda."""
    malas = _peleadas(prendas)
    r = {}
    for p in prendas:
        otras = [q.id for q in prendas if q.papel != p.papel]
        r[p.id] = sum((p.id, i) not in malas for i in otras) / len(otras) if otras else 1
    return r


class Vestidor:
    def __init__(self, con):
        filas = con.execute("SELECT clave, valor FROM sugerencias").fetchall()
        self.no = {f["clave"] for f in filas if f["valor"] == "no"}
        self.gustan = {f["clave"] for f in filas if f["valor"] == "gusta"}
        self.puntos = {f["clave"]: 5 if f["valor"] == "gusta" else 2.5 for f in filas if f["valor"] != "no"}

    def _preparar(self, d: Dia, usados: Usados) -> "_Contexto":
        return _Contexto(self, d, usados)

    def juzgar(self, ids: list[int], d: Dia, usados: Usados) -> set[str]:
        """Las pegas de un outfit ya hecho."""
        prendas = [d.entre[i] for i in ids]
        pegas = self._preparar(d, usados).pegas(prendas)
        return pegas | ({"chirria"} if not self._pega_bien(prendas) else set())

    def _pega_bien(self, prendas: list[Prenda]) -> bool:
        clave = clave_de(p.id for p in prendas)
        return clave in self.gustan or clave not in self.no and not any(a.grave for a in avisos(prendas))

    def elegir(self, d: Dia, usados: Usados, *, fijas: Iterable[int] = (), saltar: Iterable[str] = (), estreno: dict[int, float] | None = None) -> Eleccion | None:
        """El mejor outfit para ese día, o nada si falta ropa o nada pega. estreno: lo que cuesta sacar cada prenda (para la maleta)."""
        c, estreno, saltar = self._preparar(d, usados), estreno or {}, set(saltar)
        zonas = defaultdict(list)
        for p in d.entre.values():
            zonas[p.papel].append((c.coste_de(p) + estreno.get(p.id, 0), p.id))
        sueltas = {i: coste for z, tope in TOPE.items() for coste, i in sorted(zonas[z])[:tope]}
        fijas = [d.entre[i] for i in fijas if i in d.entre]
        sueltas |= {p.id: 0 for p in fijas}
        opciones = []
        for prendas in combinaciones([d.entre[i] for i in sueltas], fijas):
            clave = clave_de(p.id for p in prendas)
            if clave not in saltar and clave not in self.no:
                opciones.append((sum(sueltas[p.id] for p in prendas) + c.coste_junto(prendas, clave), clave, prendas))
        for coste, _, prendas in sorted(opciones, key=lambda o: o[:2]):
            if self._pega_bien(prendas):
                return Eleccion([p.id for p in colocadas(prendas)], c.pegas(prendas), coste)
        return None


class _Contexto:
    """Un día y lo que lo rodea, con lo que no depende de la combinación ya calculado."""

    def __init__(self, v: Vestidor, d: Dia, usados: Usados):
        self.v, self.d = v, d
        self.sensacion = d.tiempo.sensacion if d.tiempo else TIPICA[d.fecha.month - 1]
        self.llueve = bool(d.tiempo and d.tiempo.llueve)
        self.moja = bool(d.tiempo and d.tiempo.puede_mojar)
        self.de_noche = abrigo_de_noche(d.tiempo.minima if d.tiempo else None)
        self.vale = _estaciones(d, self.sensacion)
        self.usos: dict[int, list[int]] = defaultdict(list)
        self.outfits: dict[frozenset[int], int] = {}
        for fecha, outfits in usados.items():
            lejos = abs((fecha - d.fecha).days)
            if not lejos:
                continue
            for ids in outfits:
                for i in ids:
                    self.usos[i].append(lejos)
                base = _base(ids, d)
                self.outfits[base] = min(lejos, self.outfits.get(base, lejos))

    def _fuera_de_epoca(self, p: Prenda) -> bool:
        return bool(p.temporadas) and not self.vale & set(p.temporadas)

    def coste_de(self, p: Prenda) -> float:
        coste = sum(REPETIR.get(p.papel, 0) / n for n in self.usos[p.id] if n <= CERCA)
        coste += 40 * (p.papel in ("arriba", "abajo") and 1 in self.usos[p.id])
        coste += COSTE_PEGA["temporada"] * self._fuera_de_epoca(p)
        coste += COSTE_PEGA["ante"] * (self.moja and de_ante(p))
        coste += 3 * (self.moja and p.papel == "capa" and not aguanta_agua(p))
        coste += 3 * (self.sensacion < 11 and p.papel == "arriba" and abrigo(p) < 2)  # en camiseta bajo el abrigo se pasa frío al quitárselo
        coste += 3 * (p.papel == "calzado" and p.formalidad == 1)  # lo de correr, para correr
        dias = (self.d.fecha - date.fromisoformat(p.ultimo_uso)).days if p.ultimo_uso else 60
        return coste - min(max(dias, 0), 60) / 60  # algo de ventaja para lo que lleva tiempo sin salir

    def _abrigo_de_mas(self, prendas: list[Prenda]) -> float:
        return sum(map(abrigo, prendas)) - hace_falta(self.sensacion)

    def _sin_paraguas(self, prendas: list[Prenda]) -> bool:
        return self.llueve and self.sensacion < 20 and not any(map(aguanta_agua, prendas))

    def coste_junto(self, prendas: list[Prenda], clave: str) -> float:
        sobra = self._abrigo_de_mas(prendas)
        coste = max(0, sobra - 0.5) + 1.5 * max(0, -sobra)
        coste += sum(COSTE_PEGA[p] for p in self._pegas_juntas(prendas, sobra) if p in COSTE_PEGA)
        coste += 3 * max(0, self.de_noche - max((abrigo(p) for p in prendas if p.papel == "capa"), default=0))
        hace = self.outfits.get(_base((p.id for p in prendas), self.d))
        coste += 0 if hace is None else 40 if hace < CERCA else 4 if hace < 3 * CERCA else 0
        sin_capa = clave_de(p.id for p in prendas if p.papel != "capa")
        coste -= self.v.puntos.get(clave) or 0.6 * self.v.puntos.get(sin_capa, 0)
        return coste + 1.5 * crc32(f"{self.d.fecha}:{clave}".encode()) / 2**32  # a igualdad, cada día le toca a uno

    def _pegas_juntas(self, prendas: list[Prenda], sobra: float) -> set[str]:
        return {n for n, si in (("frio", sobra < -3), ("calor", sobra > 3), ("lluvia", self._sin_paraguas(prendas))) if si}

    def pegas(self, prendas: list[Prenda]) -> set[str]:
        r = self._pegas_juntas(prendas, self._abrigo_de_mas(prendas))
        for p in prendas:
            r |= {"temporada"} if self._fuera_de_epoca(p) else set()
            r |= {"ante"} if self.moja and de_ante(p) else set()
            r |= {f"repite_{p.papel}"} if p.papel in ("arriba", "abajo") and 1 in self.usos[p.id] else set()
        return r | ({"repite_outfit"} if self.outfits.get(_base((p.id for p in prendas), self.d), CERCA) < CERCA else set())
