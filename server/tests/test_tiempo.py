from datetime import date, datetime, timedelta

import httpx
import pytest

from app import prendas, tiempo

HOY = date(2026, 12, 30)
AHORA = datetime(2026, 12, 30, 8)
MADRID = tiempo.Lugar("Madrid", 40.42, -3.7)


def respuesta(desde=HOY, dias=16, maxima=11.4, minima=4.3, mm=0.0, prob=0, codigo=3):
    fechas = [(desde + timedelta(days=i)).isoformat() for i in range(dias)]
    return {"daily": {"time": fechas, "weather_code": [codigo] * dias, "temperature_2m_max": [maxima] * dias, "temperature_2m_min": [minima] * dias,
                      "apparent_temperature_max": [maxima - 3] * dias, "apparent_temperature_min": [minima - 3] * dias,
                      "precipitation_sum": [mm] * dias, "precipitation_probability_max": [prob] * dias}}


class Red:
    """Doble de Open-Meteo: apunta lo que se le pide."""

    def __init__(self, cuerpo=None, error=None):
        self.cuerpo, self.error, self.pedidas = cuerpo, error, []

    def __call__(self, url, params):
        self.pedidas.append((url, params))
        if self.error:
            raise self.error
        return self.cuerpo


@pytest.fixture
def red(monkeypatch):
    r = Red(respuesta())
    monkeypatch.setattr(tiempo, "_pedir", r)
    return r


def test_guarda_la_prevision_y_no_la_vuelve_a_pedir_en_unas_horas(con, red):
    assert tiempo.prevision(con, MADRID, AHORA) is None
    assert tiempo.caducada(con, MADRID, AHORA)
    assert tiempo.actualizar(con, [MADRID], AHORA) is True
    p = tiempo.prevision(con, MADRID, AHORA)
    assert (p.dias[HOY].maxima, p.dias[HOY].minima, p.dias[HOY].cielo) == (11, 4, "nubes")
    assert date(2027, 1, 14) in p.dias and date(2027, 1, 15) not in p.dias
    assert tiempo.actualizar(con, [MADRID], AHORA + timedelta(hours=2)) is False
    assert len(red.pedidas) == 1
    tiempo.actualizar(con, [MADRID], AHORA + timedelta(hours=4))
    assert len(red.pedidas) == 2


def test_solo_salen_coordenadas_con_dos_decimales(con, red):
    tiempo.actualizar(con, [tiempo.Lugar("Mi casa", 40.416775, -3.703790)], AHORA)
    params = red.pedidas[0][1]
    assert (params["latitude"], params["longitude"]) == ("40.42", "-3.70")
    assert "Mi casa" not in str(red.pedidas)


@pytest.mark.parametrize("error", [httpx.ConnectError("sin red"), httpx.ReadTimeout("lenta"), ValueError("no es JSON")])
def test_sin_red_no_revienta_ni_insiste_y_sirve_lo_guardado(con, red, error):
    tiempo.actualizar(con, [MADRID], AHORA)
    red.error = error
    luego = AHORA + timedelta(hours=5)
    assert tiempo.actualizar(con, [MADRID], luego) is False
    assert tiempo.actualizar(con, [MADRID], luego + timedelta(minutes=1)) is False
    assert len(red.pedidas) == 2                                    # tras un fallo se deja descansar
    assert not tiempo.caducada(con, MADRID, luego + timedelta(minutes=1))
    assert tiempo.prevision(con, MADRID, luego).dias[HOY].maxima == 11
    assert tiempo.prevision(con, MADRID, AHORA + timedelta(days=4)) is None   # demasiado vieja para fiarse


def test_sin_red_y_sin_nada_guardado_consta_el_fallo(con, red):
    red.error = httpx.ConnectError("sin red")
    tiempo.actualizar(con, [MADRID], AHORA)
    assert tiempo.prevision(con, MADRID, AHORA) is None and tiempo.ha_fallado(con, MADRID)
    red.error = None
    assert tiempo.actualizar(con, [MADRID], AHORA + timedelta(minutes=20)) is True
    assert not tiempo.ha_fallado(con, MADRID)


@pytest.mark.parametrize("cuerpo", [{}, {"daily": {}}, {"daily": {"time": ["2026-12-30"]}}, [], None])
def test_una_respuesta_rara_es_un_fallo_mas(con, red, cuerpo):
    red.cuerpo = cuerpo
    assert tiempo.actualizar(con, [MADRID], AHORA) is False
    assert tiempo.ha_fallado(con, MADRID)


def test_un_dia_sin_temperatura_se_salta(con, red):
    red.cuerpo["daily"]["temperature_2m_max"][15] = None
    red.cuerpo["daily"]["precipitation_probability_max"][14] = None
    tiempo.actualizar(con, [MADRID], AHORA)
    dias = tiempo.prevision(con, MADRID, AHORA).dias
    assert date(2027, 1, 14) not in dias and dias[date(2027, 1, 13)].prob is None


@pytest.mark.parametrize("mm, prob, codigo, llueve", [(0, 0, 3, False), (1.4, 28, 61, False), (6.2, 80, 63, True), (0.1, 60, 51, False), (5, None, 63, True), (0.4, None, 51, False), (3, 45, 61, True)])
def test_cuando_cuenta_como_lluvia(mm, prob, codigo, llueve):
    assert tiempo.DiaTiempo(11, 4, 5.0, tiempo.cielo(codigo), prob, mm).llueve is llueve


def test_buscar_ciudades(con, red):
    red.cuerpo = {"results": [{"name": "Segovia", "latitude": 37.18817, "longitude": -3.60667, "country": "España", "admin1": "Andalucía"},
                              {"name": "Segovia", "latitude": 12.11667, "longitude": -61.66667, "country": "Segovia"}]}
    lista = tiempo.buscar_ciudades(" Segovia ")
    assert lista[0] == {"nombre": "Segovia", "detalle": "Andalucía, España", "lat": 37.19, "lon": -3.61}
    assert lista[1]["detalle"] == "Segovia"      # el país se llama igual, pero hay que decirlo
    assert red.pedidas[0][1]["name"] == "Segovia"
    assert tiempo.buscar_ciudades("g") == [] and len(red.pedidas) == 1
    red.cuerpo = {"generationtime_ms": 0.2}
    assert tiempo.buscar_ciudades("Xyzzy") == []
    red.error = httpx.ConnectError("sin red")
    with pytest.raises(tiempo.SinTiempo):
        tiempo.buscar_ciudades("Segovia")


def test_cada_casa_tiene_su_ciudad_y_no_se_adivina(con):
    assert tiempo.ciudad_de(con, "Madrid") == MADRID          # se llama como su ciudad
    assert tiempo.ciudad_de(con, "Pueblo") is None
    tiempo.poner_ciudad(con, "Pueblo", "Segovia", 37.18817, -3.60667)
    assert tiempo.ciudad_de(con, "Pueblo") == tiempo.Lugar("Segovia", 37.19, -3.61)
    prendas.guardar_casas(con, [("Pueblo", "Pueblo"), ("Madrid", "Madrid")])
    assert tiempo.ciudad_de(con, "Pueblo").nombre == "Segovia"
    prendas.guardar_casas(con, [("Madrid", "Madrid")])
    assert con.execute("SELECT COUNT(*) FROM casa_ciudades").fetchone()[0] == 0


@pytest.mark.parametrize("casa, nombre, lat, lon", [("Playa", "Motril", 36.7, -3.5), ("Pueblo", " ", 36.7, -3.5), ("Pueblo", "Motril", 136, -3.5), ("Pueblo", "Motril", 36, float("nan"))])
def test_ciudad_mal_puesta(con, casa, nombre, lat, lon):
    with pytest.raises(ValueError):
        tiempo.poner_ciudad(con, casa, nombre, lat, lon)


def test_hoy_es_el_de_madrid_aunque_el_servidor_este_en_otra_hora():
    from zoneinfo import ZoneInfo
    assert tiempo.hoy(datetime(2026, 12, 31, 23, 30, tzinfo=ZoneInfo("UTC"))) == date(2027, 1, 1)
