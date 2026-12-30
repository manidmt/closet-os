"""Un viaje: qué ropa meter, cuál hay ya allí y a qué casa va cada prenda al llegar y al volver."""
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import prendas, tiempo, vestir
from .db import transaccion
from .prendas import Prenda
from .sugerencias import ORDEN
from .tiempo import DiaTiempo, Lugar

MAXIMO = 31
ABRIGOS = 5  # cuántos se prueban para el viaje entero
ESTRENO = {"arriba": 4, "abajo": 9, "calzado": 6, "capa": 8}  # lo que tiene que aportar una prenda más para que merezca llevarla
MINIMO = {"arriba": 3, "abajo": 2, "calzado": 1, "capa": 1}   # si con lo que hay no sale ni un outfit


@dataclass
class Viaje:
    id: int
    casa: str | None
    desde: str | None
    nombre: str
    lugar: Lugar | None
    ida: date
    vuelta: date
    estado: str
    prendas: list[int] = field(default_factory=list)
    marcadas: list[int] = field(default_factory=list)

    @property
    def dias(self) -> list[date]:
        return [self.ida + timedelta(days=n) for n in range((self.vuelta - self.ida).days + 1)]


def obtener(con, viaje_id: int) -> Viaje:
    f = con.execute("SELECT * FROM viajes WHERE id = ?", (viaje_id,)).fetchone()
    if not f:
        raise LookupError(f"No existe el viaje {viaje_id}")
    lugar = Lugar(f["ciudad"], f["lat"], f["lon"]) if f["ciudad"] else tiempo.ciudad_de(con, f["casa"]) if f["casa"] else None
    lleva = con.execute("""SELECT vp.* FROM viaje_prendas vp JOIN prendas p ON p.id = vp.prenda_id
                           WHERE vp.viaje_id = ? AND p.estado = 'activa' AND (? = 'preparando' OR vp.llevada) ORDER BY vp.rowid""", (viaje_id, f["estado"])).fetchall()
    return Viaje(f["id"], f["casa"], f["desde"], f["ciudad"] or f["casa"] or "tu viaje", lugar, date.fromisoformat(f["ida"]), date.fromisoformat(f["vuelta"]), f["estado"],
                 [p["prenda_id"] for p in lleva], [p["prenda_id"] for p in lleva if p["marcada"]])


def vivo(con) -> Viaje | None:
    """El viaje que se prepara o en el que se está. Solo hay uno."""
    f = con.execute("SELECT id FROM viajes WHERE estado != 'terminado' ORDER BY id DESC LIMIT 1").fetchone()
    return obtener(con, f["id"]) if f else None


def alli(con, v: Viaje) -> list[Prenda]:
    """La ropa que vive en el destino, sin contar la que se lleva."""
    return [p for p in prendas.buscar(con, casa=v.casa) if p.papel in ORDEN and p.id not in v.prendas] if v.casa else []


def _de_casa(con, casa: str | None) -> list[Prenda]:
    return [p for p in prendas.buscar(con, casa=casa) if p.papel in ESTRENO]


def ropa(con, v: Viaje) -> dict[int, Prenda]:
    """Lo que habrá a mano en el destino."""
    return {p.id: p for p in [*(prendas.obtener(con, i) for i in v.prendas), *alli(con, v)] if p.papel in ORDEN}


def cuantos_outfits(con, v: Viaje) -> int:
    return vestir.cuantos(list(ropa(con, v).values()))


# --- Hacerla ------------------------------------------------------------------

def _planes(con, dias: list[date]) -> dict[date, list[int]]:
    filas = con.execute("""SELECT o.fecha, op.prenda_id FROM outfits o JOIN outfit_prendas op ON op.outfit_id = o.id JOIN prendas p ON p.id = op.prenda_id
                           WHERE o.estado = 'planificado' AND p.estado = 'activa' AND o.fecha BETWEEN ? AND ? ORDER BY op.orden""", (dias[0].isoformat(), dias[-1].isoformat()))
    r: dict[date, list[int]] = {}
    for f in filas:
        r.setdefault(date.fromisoformat(f["fecha"]), []).append(f["prenda_id"])
    return r


def _elegir(con, v: Viaje, tiempos: dict[date, DiaTiempo | None]) -> list[int]:
    """Viste el viaje día a día. Sacar una prenda nueva cuesta, y menos si combina con mucho: así entran pocas y dan para más.

    El abrigo es uno para todos los días: se prueba el viaje entero con cada uno, y también pudiendo llevar varios, y gana el mejor."""
    aqui, hay = _de_casa(con, v.desde), alli(con, v)
    todas = {p.id: p for p in [*aqui, *hay]}
    combina = vestir.versatilidad(list(todas.values()))
    estreno = {p.id: ESTRENO[p.papel] * (1.4 - 0.6 * combina[p.id]) for p in aqui}
    vestidor, planes = vestir.Vestidor(con), _planes(con, v.dias)

    def probar(entre: dict[int, Prenda]) -> tuple[float, set[int]]:
        total, dentro = 0.0, {i for ids in planes.values() for i in ids}
        usados = {f: [ids] for f, ids in planes.items()}
        for dia in v.dias:
            if dia in planes:
                continue
            e = vestidor.elegir(vestir.Dia(dia, tiempos.get(dia), entre), usados, estreno={i: c for i, c in estreno.items() if i not in dentro})
            if not e:
                return float("inf"), dentro
            total += e.coste
            usados[dia] = [e.prendas]
            dentro |= set(e.prendas)
        return total, dentro

    abrigos = sorted((p for p in aqui if p.papel == "capa"), key=lambda p: estreno[p.id])[:ABRIGOS]
    pruebas = [probar(todas), *(probar({i: p for i, p in todas.items() if p.papel != "capa" or p.id == uno.id or i not in estreno}) for uno in abrigos)]
    coste, dentro = min(pruebas, key=lambda x: x[0])
    if coste == float("inf"):  # no sale ni un outfit: lo que más combine de cada zona
        for papel, n in MINIMO.items():
            dentro |= {p.id for p in sorted((p for p in aqui if p.papel == papel), key=lambda p: estreno[p.id])[:n]}
    orden = {z: n for n, z in enumerate(ORDEN)}
    return sorted(dentro - {p.id for p in hay}, key=lambda i: (orden.get(prendas.obtener(con, i).papel, 9), i))


def crear(con, ida: date, vuelta: date, *, casa: str | None = None, ciudad: Lugar | None = None, tiempos: dict[date, DiaTiempo | None] | None = None) -> Viaje:
    if (casa is None) == (ciudad is None):
        raise ValueError("Falta decir a dónde vas: a una de tus casas o a otra ciudad")
    if casa and casa not in prendas.casas(con):
        raise ValueError(f"casa: «{casa}» no existe")
    if vuelta < ida:
        raise ValueError("La vuelta tiene que ser después de la ida")
    if vuelta < tiempo.hoy():
        raise ValueError("Esas fechas ya han pasado")
    if (vuelta - ida).days >= MAXIMO:
        raise ValueError(f"La maleta es para {MAXIMO} días como mucho")
    _solo_uno(con)
    desde = prendas.casa_actual(con)
    if casa == desde:
        raise ValueError(f"Ya estás en {casa}")
    elegidas = _elegir(con, Viaje(0, casa, desde, "", ciudad, ida, vuelta, "preparando"), tiempos or {})  # tarda: fuera de la transacción
    with transaccion(con):
        _solo_uno(con)
        vid = con.execute("INSERT INTO viajes (casa, desde, ciudad, lat, lon, ida, vuelta) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (casa, desde, ciudad and ciudad.nombre, ciudad and ciudad.lat, ciudad and ciudad.lon, ida.isoformat(), vuelta.isoformat())).lastrowid
        _meter(con, vid, elegidas)
        return obtener(con, vid)


def _solo_uno(con) -> None:
    if otro := vivo(con):
        raise ValueError(f"Ya tienes un viaje a medias: {otro.nombre}")


def _meter(con, viaje_id: int, ids: list[int]) -> None:
    con.executemany("INSERT INTO viaje_prendas (viaje_id, prenda_id) VALUES (?, ?) ON CONFLICT DO NOTHING", [(viaje_id, i) for i in ids])


def _preparando(con, viaje_id: int) -> Viaje:
    v = obtener(con, viaje_id)
    if v.estado != "preparando":
        raise ValueError("Esa maleta ya está cerrada: ya estás allí o has vuelto")
    return v


def editar(con, viaje_id: int, *, quitar: list[int] = [], poner: list[int] = []) -> Viaje:
    with transaccion(con):
        v = _preparando(con, viaje_id)
        for i in poner:
            p = prendas.obtener(con, i)
            if p.estado != "activa":
                raise ValueError(f"{p.nombre or 'Esa prenda'} no está en tu armario")
            if v.casa and p.casa == v.casa:
                raise ValueError(f"{p.nombre or 'Esa prenda'} ya está en {v.casa}")
        con.executemany("DELETE FROM viaje_prendas WHERE viaje_id = ? AND prenda_id = ?", [(viaje_id, i) for i in quitar])
        _meter(con, viaje_id, poner)
        return obtener(con, viaje_id)


def marcar(con, viaje_id: int, prenda_id: int, dentro: bool) -> None:
    _preparando(con, viaje_id)
    if not con.execute("UPDATE viaje_prendas SET marcada = ? WHERE viaje_id = ? AND prenda_id = ?", (dentro, viaje_id, prenda_id)).rowcount:
        raise LookupError("Esa prenda no está en la maleta")


def borrar(con, viaje_id: int) -> None:
    if obtener(con, viaje_id).estado == "alli":
        raise ValueError("Ya estás allí: pulsa «Vuelvo» para deshacer el viaje")
    con.execute("DELETE FROM viajes WHERE id = ?", (viaje_id,))


# --- Ir y volver --------------------------------------------------------------

def llegar(con, viaje_id: int, llevo: list[int]) -> Viaje:
    """La ropa que se ha llevado pasa a estar allí. A otra ciudad no se muda nada: solo consta que se ha ido."""
    with transaccion(con):
        v = obtener(con, viaje_id)
        if v.estado != "preparando":
            return v
        if fuera := set(llevo) - set(v.prendas):
            raise ValueError(f"No está en la maleta: {', '.join(prendas.obtener(con, i).nombre or str(i) for i in fuera)}")
        con.executemany("UPDATE viaje_prendas SET llevada = 1, marcada = 1 WHERE viaje_id = ? AND prenda_id = ?", [(viaje_id, i) for i in llevo])
        con.execute("UPDATE viajes SET estado = 'alli' WHERE id = ?", (viaje_id,))
        if v.casa:
            for i in llevo:
                prendas.actualizar(con, i, {"casa": v.casa}, "usuario")
            prendas.fijar_casa_actual(con, v.casa)
        return obtener(con, viaje_id)


def volver(con, viaje_id: int, se_quedan: list[int]) -> None:
    """Deshace el viaje: lo que se llevó vuelve a su casa, menos lo que se queda allí o se ha movido a mano."""
    with transaccion(con):
        v = obtener(con, viaje_id)
        if v.estado != "alli":
            return
        con.execute("UPDATE viajes SET estado = 'terminado' WHERE id = ?", (viaje_id,))
        if v.casa and v.desde:
            for i in v.prendas:
                if i not in se_quedan and prendas.obtener(con, i).casa == v.casa:
                    prendas.actualizar(con, i, {"casa": v.desde}, "usuario")
            prendas.fijar_casa_actual(con, v.desde)
