"""Tu año en ropa: solo lo que se puede afirmar con los días apuntados. Los planes y lo que está por confirmar no cuentan."""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import prendas, tono
from .sugerencias import de_temporada

MESES_SIN_SALIR = timedelta(days=60)
DIAS_PARA_OPINAR = 15  # con menos días apuntados no se saca ninguna conclusión
DIFERENCIA = 10        # puntos entre lo que hay y lo que se pone para que merezca decirse

_FAMILIAS = {
    "Negros": ("negro", "negro lavado", "antracita"),
    "Grises": ("gris",),
    "Blancos": ("blanco", "crudo", "marfil", "hueso"),
    "Azules": ("azul", "vaquero", "turquesa"),
    "Marrones y beis": ("beige", "arena", "camel", "piedra", "topo", "visón", "tostado", "tabaco", "marrón", "caqui"),
    "Verdes": ("verde",),
    "Rojos y rosas": ("burdeos", "granate", "rojo", "coral", "rosa", "fucsia"),
    "Morados": ("malva", "lila", "ciruela", "morado"),
    "Amarillos y naranjas": ("mostaza", "amarillo", "naranja", "teja"),
}


@dataclass
class Uso:
    prenda_id: int
    dias: int


@dataclass
class Olvidada:
    prenda_id: int
    ultimo_uso: str | None


@dataclass
class Coste:
    prenda_id: int
    precio: float
    usos: int
    por_uso: float
    de_antes: int  # usos traídos del registro antiguo, sin fecha


@dataclass
class Familia:
    nombre: str
    prendas: list[int]  # las que hay, de más oscura a más clara
    usos: int


@dataclass
class Dia:
    fecha: str
    prendas: list[int]


@dataclass
class Resumen:
    desde: str
    hasta: str
    anios: list[int]  # solo si hay días de antes de los últimos doce meses
    primer_dia: str | None
    dias: int
    usadas: int
    total: int
    calendario: list[Dia] = field(default_factory=list)
    mas_puestas: list[Uso] = field(default_factory=list)
    olvidadas: list[Olvidada] | None = None  # None: todavía no se puede saber
    familias: list[Familia] = field(default_factory=list)
    contraste: str | None = None
    coste: list[Coste] = field(default_factory=list)
    con_precio_sin_usos: int = 0
    sin_precio: list[int] = field(default_factory=list)


def familia(nombre: str | None, hexa: str | None) -> str:
    if not nombre and hexa:
        nombre = tono.nombrar(hexa)
    return next((f for f, palabras in _FAMILIAS.items() if nombre and (nombre in palabras or nombre.split()[0] in palabras)), "Otros")


def _calendario(con, desde: date, hasta: date) -> list[Dia]:
    filas = con.execute("""SELECT o.fecha, op.prenda_id FROM outfits o JOIN outfit_prendas op ON op.outfit_id = o.id
                           WHERE o.estado = 'puesto' AND o.fecha BETWEEN ? AND ? ORDER BY o.fecha, o.id, op.orden""", (desde.isoformat(), hasta.isoformat()))
    dias: dict[str, list[int]] = {}
    for f in filas:
        if f["prenda_id"] not in dias.setdefault(f["fecha"], []):
            dias[f["fecha"]].append(f["prenda_id"])
    return [Dia(*d) for d in dias.items()]


def _olvidadas(con, activas: list[prendas.Prenda], primer_dia: date, hoy: date) -> list[Olvidada] | None:
    limite = hoy - MESES_SIN_SALIR
    if primer_dia > limite or len(_calendario(con, limite, hoy)) < DIAS_PARA_OPINAR:
        return None
    creadas = {f["id"]: f["creada"][:10] for f in con.execute("SELECT id, creada FROM prendas")}
    r = [Olvidada(p.id, p.ultimo_uso) for p in activas
         if (p.ultimo_uso or "") < limite.isoformat() and creadas[p.id] <= limite.isoformat() and de_temporada([p], hoy)]
    return sorted(r, key=lambda o: (o.ultimo_uso or "", o.prenda_id))


def _contraste(familias: list[Familia], usos: Counter) -> str | None:
    total, puestas = sum(len(f.prendas) for f in familias), sum(usos.values())
    partes = [(f.nombre, 100 * len(f.prendas) / total, 100 * f.usos / puestas) for f in familias if f.nombre != "Otros"]
    nombre, hay, se_pone = max(partes, key=lambda p: p[2] - p[1], default=("", 0, 0))
    return f"Los {nombre.lower()} son el {hay:.0f} % de tu armario y el {se_pone:.0f} % de lo que te pones." if se_pone - hay >= DIFERENCIA else None


def calcular(con, hoy: date, anio: int | None = None) -> Resumen:
    """De los últimos doce meses o de un año concreto. El coste por uso cuenta desde siempre: no es cosa de un año."""
    if anio is not None and not 2000 <= anio <= hoy.year:
        raise ValueError("Ese año no vale")
    desde, hasta = (date(anio, 1, 1), min(hoy, date(anio, 12, 31))) if anio else (hoy - timedelta(days=364), hoy)
    con_dias = [f["fecha"] for f in con.execute("SELECT DISTINCT fecha FROM outfits WHERE estado = 'puesto' AND fecha <= ? ORDER BY fecha", (hoy.isoformat(),))]
    primero = con_dias[0] if con_dias else None
    antes = primero is not None and primero < (hoy - timedelta(days=364)).isoformat()
    todas = {p.id: p for p in prendas.buscar(con, estado=None)}
    activas = [p for p in todas.values() if p.estado == "activa"]
    calendario = _calendario(con, desde, hasta)
    usos = Counter(i for d in calendario for i in d.prendas)

    de_familia, usos_familia = {}, Counter()
    for p in activas:
        de_familia.setdefault(familia(p.tono, p.tono_hex), []).append(p)
    for i, n in usos.items():
        usos_familia[familia(todas[i].tono, todas[i].tono_hex)] += n
    luz = lambda p: (tono.color(p.tono_hex)[0] if p.tono_hex else 0, p.id)
    familias = sorted((Familia(n, [p.id for p in sorted(l, key=luz)], usos_familia[n]) for n, l in de_familia.items()), key=lambda f: (f.nombre == "Otros", -len(f.prendas), f.nombre))

    con_precio = [p for p in activas if p.precio is not None]
    previos = {f["id"]: f["usos_previos"] for f in con.execute("SELECT id, usos_previos FROM prendas")}
    return Resumen(
        desde.isoformat(), hasta.isoformat(), sorted({int(f[:4]) for f in con_dias}, reverse=True) if antes else [], primero,
        len(calendario), sum(1 for p in activas if p.id in usos), len(activas), calendario,
        mas_puestas=[Uso(i, n) for i, n in sorted(usos.items(), key=lambda u: (-u[1], u[0])) if n > 1][:12],
        olvidadas=_olvidadas(con, activas, date.fromisoformat(primero), hoy) if primero else None,
        familias=familias, contraste=_contraste(familias, usos_familia) if familias and len(calendario) >= DIAS_PARA_OPINAR else None,
        coste=sorted((Coste(p.id, p.precio, p.usos, round(p.precio / p.usos, 2), previos[p.id]) for p in con_precio if p.usos), key=lambda c: (c.por_uso, c.prenda_id)),
        con_precio_sin_usos=sum(1 for p in con_precio if not p.usos),
        sin_precio=[p.id for p in sorted(activas, key=lambda p: (-p.usos, p.id)) if p.precio is None])
