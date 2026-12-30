"""Siete días con su tiempo y un outfit para cada uno. También viste los días de un viaje con lo que va en la maleta."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zlib import crc32

from . import maleta, outfits, prendas, tiempo, vestir
from .db import transaccion
from .prendas import Prenda
from .sugerencias import OBLIGATORIOS, Sugerencia, clave_de, disponibles, ids_de
from .tiempo import Lugar

DIAS = 7
MEMORIA = timedelta(days=21)      # hasta dónde se mira lo que se ha llevado
PREGUNTAR = timedelta(days=3)     # un plan que no se confirmó se pregunta estos días y luego se olvida
_EN_UN_PLAN = {"frio": "Con esto vas a pasar frío", "calor": "Con esto vas a pasar calor"}


@dataclass(frozen=True)
class Sitio:
    """Dónde se está un día y qué ropa hay allí."""
    clave: str
    casa: str | None
    ciudad: Lugar | None
    ropa: dict[int, Prenda]

    @property
    def huella(self) -> str:
        return f"{crc32(clave_de(self.ropa).encode()):08x}"


def _sitios(con, fechas: list[date], hoy: date) -> dict[date, Sitio]:
    """Cada día en su sitio: en casa, o en el destino si hay un viaje por medio."""
    casa, v = prendas.casa_actual(con), maleta.vivo(con)
    en_casa = Sitio(casa, casa, tiempo.ciudad_de(con, casa), disponibles(con))
    if not v or v.estado == "preparando" and v.vuelta < hoy:
        return dict.fromkeys(fechas, en_casa)
    fuera = Sitio(f"viaje:{v.id}", v.casa, v.lugar, maleta.ropa(con, v))
    if v.estado == "preparando":
        return {f: fuera if v.ida <= f <= v.vuelta else en_casa for f in fechas}
    if v.casa and v.desde and casa == v.casa:  # allí: a la vuelta estará lo que se quedó en casa y lo que se trae
        vuelta = {p.id: p for p in [*prendas.buscar(con, casa=v.desde), *(fuera.ropa[i] for i in v.prendas if i in fuera.ropa)] if p.papel in vestir.TOPE}
        en_casa = Sitio(v.desde, v.desde, tiempo.ciudad_de(con, v.desde), vuelta)
    return {f: fuera if f <= max(v.vuelta, hoy) or hoy > v.vuelta else en_casa for f in fechas}


def _semana(hoy: date) -> list[date]:
    return [hoy + timedelta(days=n) for n in range(DIAS)]


def actualizar_tiempo(con, hoy: date, ahora: datetime) -> bool:
    """Pide la previsión que falte para la semana y el viaje. Devuelve si hay algo nuevo. Es lo único que sale a la red."""
    v = maleta.vivo(con)
    lugares = [s.ciudad for s in _sitios(con, _semana(hoy), hoy).values()] + [v and v.lugar]
    return tiempo.actualizar(con, [l for l in lugares if l], ahora)


def _estado_tiempo(con, sitios: dict[date, Sitio], ahora: datetime) -> dict:
    ciudades = {s.ciudad.punto: s.ciudad for s in sitios.values() if s.ciudad}.values()
    primera = next(iter(sitios.values())).ciudad
    pedir = any(tiempo.caducada(con, l, ahora) for l in ciudades)
    if not primera:
        estado = "sin_ciudad"
    elif tiempo.prevision(con, primera, ahora):
        estado = "bien"
    else:
        estado = "fallo" if tiempo.ha_fallado(con, primera) and not pedir else "pendiente"
    return {"estado": estado, "pedir": pedir}


def _avisos_plan(con, ids: list[int], pegas: set[str], sitio: Sitio) -> list[str]:
    r = []
    for i in ids:
        if i not in sitio.ropa:
            p = prendas.obtener(con, i)
            donde = "ya no está en tu armario" if p.estado != "activa" else f"no está en {sitio.casa}" if sitio.casa and p.casa != sitio.casa else "no va en la maleta"
            r.append(f"{p.nombre or 'Una prenda'} {donde}")
    if "ante" in pegas:
        r.append(f"Puede llover y es de ante: {', '.join(sitio.ropa[i].nombre or 'una prenda' for i in ids if i in sitio.ropa and vestir.de_ante(sitio.ropa[i]))}")
    return r + [t for p, t in _EN_UN_PLAN.items() if p in pegas]


def _explicar(con, d: vestir.Dia, ids: list[int]) -> tuple[str | None, str | None]:
    """Título y motivo: lo que obliga el tiempo o, si no, lo que pensó la IA al sugerirlo."""
    f = con.execute("SELECT titulo, motivo FROM sugerencias WHERE clave = ?", (clave_de(ids),)).fetchone()
    capa = next((d.entre[i] for i in ids if i in d.entre and vestir.aguanta_agua(d.entre[i])), None)
    if d.tiempo and d.tiempo.llueve and capa:
        return f and f["titulo"], f"Llueve: {capa.nombre or capa.tipo} y nada de ante"
    return (f["titulo"], f["motivo"]) if f else (None, None)


def _vestir(con, fechas: list[date], hoy: date, ahora: datetime) -> tuple[dict[date, Sitio], list[dict]]:
    """Lo puesto y lo planificado mandan. Lo demás se propone y se guarda para que no cambie al recargar."""
    sitios, vestidor = _sitios(con, fechas, hoy), vestir.Vestidor(con)
    apuntado: dict[date, list[outfits.Outfit]] = {}
    for o in outfits.historial(con, min(hoy, fechas[0]) - MEMORIA, fechas[-1] + timedelta(days=vestir.CERCA)):
        apuntado.setdefault(o.fecha, []).append(o)
    usados: vestir.Usados = {f: [o.prendas for o in lista if o.prendas and (o.estado != "planificado" or f >= hoy)] for f, lista in apuntado.items()}
    guardadas = {date.fromisoformat(f["fecha"]): f for f in con.execute("SELECT * FROM semana_propuestas WHERE fecha >= ?", (hoy.isoformat(),))}
    for f, g in guardadas.items():
        if f < fechas[0] and not usados.get(f):
            usados[f] = [ids_de(g["clave"])]
    previsiones = {l.punto: tiempo.prevision(con, l, ahora) for l in {s.ciudad for s in sitios.values()} if l}
    dias, nuevas = [], []
    for fecha in fechas:
        sitio = sitios[fecha]
        prev = previsiones.get(sitio.ciudad.punto) if sitio.ciudad else None
        d = vestir.Dia(fecha, prev.dias.get(fecha) if prev else None, sitio.ropa)
        del_dia = {e: o for e in ("planificado", "por_confirmar", "puesto") for o in apuntado.get(fecha, []) if o.estado == e}
        o = del_dia.get("puesto") or del_dia.get("por_confirmar") or del_dia.get("planificado")
        titulo = motivo = None
        avisos: list[str] = []
        if o:
            estado, ids = {"planificado": "plan"}.get(o.estado, o.estado), o.prendas
            if estado == "plan":
                avisos = _avisos_plan(con, ids, vestidor.juzgar([i for i in ids if i in sitio.ropa], d, {}), sitio)
        else:
            e = _guardada(vestidor, guardadas.get(fecha), d, sitio, usados)
            if not e and (e := vestidor.elegir(d, usados)):
                nuevas.append((fecha.isoformat(), clave_de(e.prendas), sitio.clave, d.tiempo is not None, ",".join(sorted(e.pegas)), sitio.huella))
            estado, ids = ("propuesta", e.prendas) if e else ("nada", [])
            if e:
                usados[fecha] = [ids]
                avisos = [t for p, t in vestir.PEGAS.items() if p in e.pegas]
        if ids and estado != "puesto":
            titulo, motivo = _explicar(con, d, ids)
        dias.append({"fecha": fecha, "estado": estado, "outfit_id": o.id if o else None, "prendas": ids, "titulo": titulo, "motivo": motivo, "avisos": avisos,
                     "casa": sitio.casa, "ciudad": sitio.ciudad.nombre if sitio.ciudad else None, "ropa": list(sitio.ropa),
                     "tiempo": d.tiempo and {"maxima": d.tiempo.maxima, "minima": d.tiempo.minima, "cielo": d.tiempo.cielo, "prob": d.tiempo.prob, "llueve": d.tiempo.llueve}})
    if nuevas:
        with transaccion(con):
            con.execute("DELETE FROM semana_propuestas WHERE fecha < ?", (hoy.isoformat(),))
            con.executemany("INSERT OR REPLACE INTO semana_propuestas (fecha, clave, lugar, con_tiempo, pegas, armario) VALUES (?, ?, ?, ?, ?, ?)", nuevas)
    return sitios, dias


def _guardada(vestidor: vestir.Vestidor, g, d: vestir.Dia, sitio: Sitio, usados: vestir.Usados) -> vestir.Eleccion | None:
    """La propuesta que ya se enseñó, mientras siga valiendo: ropa a mano y ninguna pega que no tuviera."""
    if not g or g["lugar"] != sitio.clave or d.tiempo and not g["con_tiempo"]:
        return None
    ids, tenia = ids_de(g["clave"]), set(filter(None, g["pegas"].split(",")))
    if not all(i in sitio.ropa for i in ids) or g["clave"] in vestidor.no or tenia and g["armario"] != sitio.huella:
        return None
    pegas = vestidor.juzgar(ids, d, usados)
    return vestir.Eleccion([p.id for p in vestir.colocadas([sitio.ropa[i] for i in ids])], pegas) if pegas <= tenia else None


def ver(con, hoy: date, ahora: datetime) -> dict:
    sitios, dias = _vestir(con, _semana(hoy), hoy, ahora)
    aqui, v = sitios[hoy], maleta.vivo(con)
    papeles = {p.papel for p in aqui.ropa.values()}
    return {
        "hoy": hoy, "casa": aqui.casa, "ciudad": aqui.ciudad.nombre if aqui.ciudad else None, "tiempo": _estado_tiempo(con, sitios, ahora), "dias": dias,
        "falta": [z for z in OBLIGATORIOS if z not in papeles],
        "sin_confirmar": [{"fecha": o.fecha, "prendas": o.prendas} for o in outfits.historial(con, hoy - PREGUNTAR, hoy - timedelta(days=1)) if o.estado == "planificado"],
        "viaje": v and {"nombre": v.nombre, "ida": v.ida, "vuelta": v.vuelta, "estado": v.estado, "total": len(v.prendas), "dentro": len(v.marcadas)},
    }


def otro(con, fecha: date, fijas: list[int], vistos: list[list[int]], hoy: date, ahora: datetime) -> Sugerencia | None:
    """El siguiente mejor outfit para ese día, para la ruleta."""
    sitios, dias = _vestir(con, sorted({*_semana(hoy), fecha}), hoy, ahora)
    sitio, usados = sitios[fecha], {d["fecha"]: [d["prendas"]] for d in dias if d["fecha"] != fecha and d["prendas"]}
    prev = tiempo.prevision(con, sitio.ciudad, ahora) if sitio.ciudad else None
    e = vestir.Vestidor(con).elegir(vestir.Dia(fecha, prev.dias.get(fecha) if prev else None, sitio.ropa), usados, fijas=fijas, saltar=[clave_de(v) for v in vistos if v])
    if not e:
        return None
    f = con.execute("SELECT * FROM sugerencias WHERE clave = ?", (clave_de(e.prendas),)).fetchone()
    return Sugerencia(e.prendas, f["titulo"], f["motivo"], f["ocasion"], f["origen"], f["valor"]) if f else Sugerencia(e.prendas, origen="reglas")


# --- Maleta: el viaje visto por días ------------------------------------------

def hacer_maleta(con, ida: date, vuelta: date, hoy: date, ahora: datetime, *, casa: str | None = None, ciudad: Lugar | None = None) -> maleta.Viaje:
    lugar = ciudad or (tiempo.ciudad_de(con, casa) if casa else None)
    if lugar:
        tiempo.actualizar(con, [lugar], ahora)  # aquí sí se espera, unos segundos como mucho: de él depende qué meter
    prev = tiempo.prevision(con, lugar, ahora) if lugar else None
    return maleta.crear(con, ida, vuelta, casa=casa, ciudad=ciudad, tiempos=prev.dias if prev else {})


def ver_maleta(con, hoy: date, ahora: datetime) -> dict | None:
    v = maleta.vivo(con)
    if not v:
        return None
    pasada = v.estado == "preparando" and v.vuelta < hoy
    fechas = [] if pasada else [f for f in v.dias if f >= hoy]
    sitios, dias = _vestir(con, sorted({*_semana(hoy), *fechas}), hoy, ahora) if fechas else ({}, [])  # con la semana, para que salga lo mismo en las dos pantallas
    sitios, dias = {f: sitios[f] for f in fechas}, [d for d in dias if d["fecha"] in fechas]
    return {"id": v.id, "casa": v.casa, "desde": v.desde, "nombre": v.nombre, "ciudad": v.lugar.nombre if v.lugar else None, "ida": v.ida, "vuelta": v.vuelta, "estado": v.estado,
            "prendas": v.prendas, "marcadas": v.marcadas, "alli": [p.id for p in maleta.alli(con, v)], "outfits": maleta.cuantos_outfits(con, v), "dias": dias,
            "tiempo": _estado_tiempo(con, sitios, ahora) if sitios else None}


def editar_maleta(con, viaje_id: int, *, quitar: list[int], poner: list[int]) -> None:
    with transaccion(con):
        v = maleta.editar(con, viaje_id, quitar=quitar, poner=poner)
        if poner:  # para que lo nuevo tenga sitio, los días del viaje se vuelven a pensar; al quitar, solo los que lo llevaban
            con.execute("DELETE FROM semana_propuestas WHERE fecha BETWEEN ? AND ?", (v.ida.isoformat(), v.vuelta.isoformat()))
