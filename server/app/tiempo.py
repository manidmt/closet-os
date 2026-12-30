"""Qué tiempo hace, con Open-Meteo. Nunca se espera por él: lo guardado se usa y lo nuevo se pide aparte."""
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from .prendas import casas

URL = "https://api.open-meteo.com/v1/forecast"
URL_CIUDADES = "https://geocoding-api.open-meteo.com/v1/search"
FRESCA = timedelta(hours=3)
SIRVE = timedelta(days=3)          # una previsión más vieja engaña más que ayuda
DESCANSO = timedelta(minutes=10)   # tras un fallo no se insiste
CONOCIDAS = {"Madrid": ("Madrid", 40.42, -3.70)}  # la casa que se llama como su ciudad
_CIELOS = ((0, 1, "sol"), (2, 3, "nubes"), (45, 48, "niebla"), (51, 67, "lluvia"), (71, 77, "nieve"), (80, 82, "lluvia"), (85, 86, "nieve"), (95, 99, "tormenta"))


class SinTiempo(Exception):
    """Open-Meteo no contesta o contesta algo que no se entiende."""


@dataclass(frozen=True)
class Lugar:
    nombre: str
    lat: float
    lon: float

    @property
    def punto(self) -> str:
        return f"{self.lat:.2f},{self.lon:.2f}"


@dataclass(frozen=True)
class DiaTiempo:
    maxima: int
    minima: int
    sensacion: float  # la de las horas de calle, más cerca de la máxima que de la mínima
    cielo: str
    prob: int | None
    mm: float

    @property
    def llueve(self) -> bool:
        """Lluvia que cambia lo que uno se pone, no cuatro gotas."""
        return self.mm >= 1 if self.prob is None else self.mm >= 0.5 and self.prob >= 40

    @property
    def puede_mojar(self) -> bool:
        return self.llueve or self.cielo in ("lluvia", "nieve", "tormenta")


@dataclass(frozen=True)
class Prevision:
    pedida: datetime
    dias: dict[date, DiaTiempo]


def hoy(ahora: datetime | None = None) -> date:
    """El día del usuario, esté donde esté el servidor."""
    return (ahora or datetime.now(ZoneInfo("Europe/Madrid"))).astimezone(ZoneInfo("Europe/Madrid")).date()


def cielo(codigo: int | None) -> str:
    return next((c for a, b, c in _CIELOS if codigo is not None and a <= codigo <= b), "nubes")


def _pedir(url: str, params: dict):
    r = httpx.get(url, params=params, timeout=httpx.Timeout(5, connect=3))
    r.raise_for_status()
    return r.json()


# --- Ciudades -----------------------------------------------------------------

def buscar_ciudades(texto: str) -> list[dict]:
    texto = texto.strip()
    if len(texto) < 2:
        return []
    try:
        lista = _pedir(URL_CIUDADES, {"name": texto, "count": 6, "language": "es", "format": "json"}).get("results") or []
        return [{"nombre": c["name"], "detalle": ", ".join(d for d in (c.get("admin1"), c.get("country")) if d and d != c["name"]) or c.get("country") or "",
                 "lat": round(c["latitude"], 2), "lon": round(c["longitude"], 2)} for c in lista]
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise SinTiempo("El buscador de ciudades no responde ahora mismo") from e


def lugar(nombre: str, lat: float, lon: float) -> Lugar:
    if not nombre.strip():
        raise ValueError("ciudad: falta el nombre")
    if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
        raise ValueError("ciudad: esas coordenadas no existen")
    return Lugar(nombre.strip(), round(lat, 2), round(lon, 2))


def ciudad_de(con, casa: str) -> Lugar | None:
    f = con.execute("SELECT * FROM casa_ciudades WHERE casa = ?", (casa,)).fetchone()
    if f:
        return Lugar(f["ciudad"], f["lat"], f["lon"])
    return Lugar(*CONOCIDAS[casa]) if casa in CONOCIDAS else None


def poner_ciudad(con, casa: str, nombre: str, lat: float, lon: float) -> None:
    if casa not in casas(con):
        raise ValueError(f"casa: «{casa}» no existe")
    l = lugar(nombre, lat, lon)
    con.execute("INSERT INTO casa_ciudades VALUES (?, ?, ?, ?) ON CONFLICT(casa) DO UPDATE SET ciudad = excluded.ciudad, lat = excluded.lat, lon = excluded.lon",
                (casa, l.nombre, l.lat, l.lon))


# --- Previsión ----------------------------------------------------------------

def _fila(con, l: Lugar):
    return con.execute("SELECT * FROM previsiones WHERE punto = ?", (l.punto,)).fetchone()


def _leer(diario: dict) -> dict[str, list]:
    """De la respuesta de Open-Meteo, un renglón por día. Los días sin temperatura se saltan."""
    campos = ("time", "temperature_2m_max", "temperature_2m_min", "apparent_temperature_max", "apparent_temperature_min", "weather_code", "precipitation_probability_max", "precipitation_sum")
    r = {}
    for fecha, maxima, minima, s_max, s_min, codigo, prob, mm in zip(*(diario[c] for c in campos), strict=True):
        if maxima is None or minima is None:
            continue
        sensacion = 0.65 * (maxima if s_max is None else s_max) + 0.35 * (minima if s_min is None else s_min)
        r[date.fromisoformat(fecha).isoformat()] = [round(maxima), round(minima), round(sensacion, 1), cielo(codigo), prob, mm or 0]
    if not r:
        raise ValueError("Previsión vacía")
    return r


def prevision(con, l: Lugar, ahora: datetime) -> Prevision | None:
    """La última guardada, sin tocar la red."""
    f = _fila(con, l)
    if not f or not f["datos"] or ahora - (pedida := datetime.fromisoformat(f["pedida"])) > SIRVE:
        return None
    return Prevision(pedida, {date.fromisoformat(d): DiaTiempo(*v) for d, v in json.loads(f["datos"]).items()})


def ha_fallado(con, l: Lugar) -> bool:
    f = _fila(con, l)
    return bool(f and f["fallo"])


def caducada(con, l: Lugar, ahora: datetime) -> bool:
    """Si toca volver a pedirla."""
    f = _fila(con, l)
    if not f:
        return True
    if f["fallo"] and ahora - datetime.fromisoformat(f["fallo"]) < DESCANSO:
        return False
    return not f["pedida"] or ahora - datetime.fromisoformat(f["pedida"]) >= FRESCA


def actualizar(con, lugares: list[Lugar], ahora: datetime) -> bool:
    """Pide lo que haya caducado. Devuelve si ha llegado algo nuevo; un fallo solo se apunta."""
    nuevo = False
    for l in {l.punto: l for l in lugares}.values():
        if not caducada(con, l, ahora):
            continue
        try:
            datos = _leer(_pedir(URL, {
                "latitude": f"{l.lat:.2f}", "longitude": f"{l.lon:.2f}", "timezone": "auto", "forecast_days": 16,
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,precipitation_sum,precipitation_probability_max"})["daily"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            con.execute("INSERT INTO previsiones (punto, fallo) VALUES (?, ?) ON CONFLICT(punto) DO UPDATE SET fallo = excluded.fallo", (l.punto, ahora.isoformat()))
            continue
        con.execute("INSERT INTO previsiones (punto, datos, pedida) VALUES (?, ?, ?) ON CONFLICT(punto) DO UPDATE SET datos = excluded.datos, pedida = excluded.pedida, fallo = NULL",
                    (l.punto, json.dumps(datos), ahora.isoformat()))
        nuevo = True
    return nuevo
