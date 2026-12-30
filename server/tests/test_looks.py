import json
from datetime import date

import pytest

from app import fotos, looks, outfits, prendas, sugerencias, trabajos
from app.ia.base import Analisis, CupoAgotado, Vista
from app.prendas import crear

from .conftest import hacer_jpg, vaciar

CAMISETA = Vista(tipo="camiseta", papel="arriba", tono="blanco óptico", corte="regular", grosor="fino", formalidad=2)
VAQUERO = Vista(tipo="vaquero", papel="abajo", tono="vaquero medio", corte="recto", grosor="medio", formalidad=2)
BLANCAS = Vista(tipo="zapatillas", papel="calzado", tono="blanco óptico", formalidad=2)
AMERICANA = Vista(tipo="americana", papel="capa", tono="negro", corte="a medida", grosor="medio", formalidad=4)


def mia(con, tipo, tono, **k):
    return crear(con, {"nombre": f"{tipo} {tono}", "tipo": tipo, "tono": tono, "casa": "Madrid", **k}, "usuario", estado="activa").id


@pytest.fixture
def armario(con):
    return {"blanca": mia(con, "camiseta", "blanco óptico", corte="regular", grosor="fino"), "negra": mia(con, "camiseta", "negro"), "jersey": mia(con, "jersey", "gris medio", grosor="medio"),
            "vaquero": mia(con, "vaquero", "vaquero medio", corte="ancho"), "vestir": mia(con, "pantalón", "negro", formalidad=4),
            "zapatillas": mia(con, "zapatillas", "blanco óptico"), "botas": mia(con, "botas", "topo", formalidad=3)}


def look(ctx, *vistas, personas=1, clave="k", nombre="Vaquero y blanco"):
    ctx.ia.analisis["look"] = Analisis(list(vistas), nombre=nombre, personas=personas)
    l = looks.recibir(ctx.con, hacer_jpg(), clave)
    vaciar(ctx)
    return looks.obtener(ctx.con, l.id)


def pieza(l, zona):
    return next(p for p in l.piezas if p.zona == zona)


def test_monta_un_outfit_completo_con_lo_mas_parecido(ctx, armario):
    l = look(ctx, CAMISETA, VAQUERO, BLANCAS)
    assert l.prendas == [armario["blanca"], armario["vaquero"], armario["zapatillas"]]
    assert sugerencias.completo([prendas.obtener(ctx.con, i) for i in l.prendas]) and l.avisos == []
    assert (l.procesado, l.titulo, l.falta) == (True, "Vaquero y blanco", [])
    assert pieza(l, "arriba").nivel == "igual" and pieza(l, "abajo").diferencias == ["corte más ancho"]


def test_la_foto_no_es_un_dia_ni_una_prenda(ctx, armario):
    antes = {p.id: (p.usos, p.ultimo_uso) for p in prendas.buscar(ctx.con, estado=None)}
    l = look(ctx, CAMISETA, VAQUERO, BLANCAS)
    assert outfits.historial(ctx.con, date(2000, 1, 1), date(2100, 1, 1)) == []
    assert {p.id: (p.usos, p.ultimo_uso) for p in prendas.buscar(ctx.con, estado=None)} == antes
    assert sugerencias.mirar(ctx.con, l.prendas)["puesto"] is None
    assert ctx.con.execute("SELECT COUNT(*) FROM fotos WHERE prenda_id IS NOT NULL").fetchone()[0] == 0
    assert [c for c in ctx.ia.llamadas if c[0] == "analizar"][0][2] == "look"


def test_a_la_ia_va_la_version_sin_cara(ctx, armario):
    import dataclasses
    ctx.ajustes = dataclasses.replace(ctx.ajustes, tapar_cara=True)
    look(ctx, CAMISETA)
    assert "sincara" in ctx.ia.llamadas[0][1].name


def test_lo_que_no_hay_se_dice_y_no_se_fuerza_una_capa_que_no_pega(ctx, armario):
    mia(ctx.con, "plumífero", "mostaza", grosor="grueso")
    l = look(ctx, AMERICANA, CAMISETA, VAQUERO, BLANCAS)
    capa = pieza(l, "capa")
    assert capa.nivel == "falta" and capa.prenda_id is None and l.falta == ["americana en negro"]
    assert len(l.prendas) == 3 and "Te falta: americana en negro" in l.frase


def test_si_lo_que_falta_es_obligatorio_se_pone_lo_mas_cercano(ctx, armario):
    l = look(ctx, CAMISETA, VAQUERO, Vista(tipo="sandalias", papel="calzado", tono="rojo"))
    assert pieza(l, "calzado").nivel == "falta" and pieza(l, "calzado").prenda_id and len(l.prendas) == 3


def test_si_lo_mas_parecido_no_pega_elige_la_alternativa_y_lo_cuenta(ctx, armario):
    con = ctx.con
    mia(con, "plumífero", "negro", temporadas=["invierno"])
    verano = mia(con, "camiseta", "azul", corte="regular", grosor="fino", temporadas=["verano"])
    todo_el_año = mia(con, "camiseta", "azul acero", corte="regular", grosor="fino")
    azul = Vista(tipo="camiseta", papel="arriba", tono="azul", corte="regular", grosor="fino")
    l = look(ctx, Vista(tipo="plumífero", papel="capa", tono="negro"), azul, VAQUERO, BLANCAS)
    assert todo_el_año in l.prendas and verano not in l.prendas and l.avisos == []
    assert pieza(l, "arriba").nota.startswith("camiseta azul se parece más, pero no pega") and "del mismo tiempo" in pieza(l, "arriba").nota
    l = looks.elegir(con, l.id, "arriba", verano)  # si aun así la quiere, se pone y se avisa
    assert verano in l.prendas and l.avisos[0].grave and pieza(l, "arriba").nota is None


def test_si_el_propio_look_choca_se_copia_y_se_avisa(ctx, armario):
    roja, azul = mia(ctx.con, "cazadora", "rojo"), mia(ctx.con, "camiseta", "azul")
    l = look(ctx, Vista(tipo="cazadora", papel="capa", tono="rojo"), Vista(tipo="camiseta", papel="arriba", tono="azul"), VAQUERO, BLANCAS)
    assert {roja, azul} <= set(l.prendas) and "se pelean" in l.avisos[0].texto


def test_medio_cuerpo_completa_lo_que_no_se_ve(ctx, armario):
    l = look(ctx, CAMISETA)
    assert len(l.prendas) == 3 and pieza(l, "abajo").nivel == pieza(l, "calzado").nivel == "no_se_ve"
    assert "no se ve" in l.frase.lower()


def test_sin_nadie_no_se_inventa_nada(ctx, armario):
    l = look(ctx, personas=0)
    assert (l.procesado, l.piezas, l.prendas) == (True, [], []) and "No veo ropa" in l.frase


def test_varias_personas_se_avisa(ctx, armario):
    assert "varias personas" in look(ctx, CAMISETA, VAQUERO, personas=3).aviso_personas


def test_ropa_de_mujer(ctx, armario):
    """Una falda la hace un pantalón del mismo tono; un vestido, dos piezas. No «te falta una falda»."""
    l = look(ctx, Vista(tipo="top", papel="arriba", tono="negro"), Vista(tipo="falda", papel="abajo", tono="negro"), Vista(tipo="tacones", papel="calzado", tono="topo"))
    assert l.prendas == [armario["negra"], armario["vestir"], armario["botas"]] and l.falta == []
    assert "pantalón en vez de falda" in pieza(l, "abajo").diferencias
    v = look(ctx, Vista(tipo="vestido", papel="arriba", tono="negro"), clave="v")
    assert v.prendas[:2] == [armario["negra"], armario["vestir"]] and v.falta == [] and "vestido" in v.frase


def test_solo_ropa_activa_y_de_esta_casa(ctx, armario):
    con = ctx.con
    clavada = mia(con, "vaquero", "vaquero medio", corte="recto", casa="Pueblo")
    crear(con, {"nombre": "x", "tipo": "vaquero", "tono": "vaquero medio", "corte": "recto", "casa": "Madrid"}, "usuario", estado="deseada")
    p = pieza(look(ctx, CAMISETA, VAQUERO, BLANCAS), "abajo")
    assert p.prenda_id == armario["vaquero"]
    assert [(o.prenda_id, o.casa) for o in p.opciones if o.casa] == [(clavada, "Pueblo")]


def test_lo_que_va_debajo_y_los_accesorios_se_cuentan_aparte(ctx, armario):
    l = look(ctx, Vista(tipo="camisa", papel="arriba", tono="blanco óptico", visibilidad="parcial"), Vista(tipo="jersey", papel="arriba", tono="gris medio"), VAQUERO, BLANCAS,
             Vista(tipo="gafas", papel="accesorio", tono="negro"))
    assert pieza(l, "arriba").prenda_id == armario["jersey"]
    assert [(e.tipo, e.debajo) for e in l.extras] == [("camisa", True), ("gafas", False)] and len(l.prendas) == 3


def test_cambiar_una_pieza_se_guarda(ctx, armario):
    l = look(ctx, CAMISETA, VAQUERO, BLANCAS)
    l = looks.elegir(ctx.con, l.id, "arriba", armario["negra"])
    assert l.prendas[0] == armario["negra"] == looks.obtener(ctx.con, l.id).prendas[0]
    with pytest.raises(ValueError):
        looks.elegir(ctx.con, l.id, "arriba", armario["botas"])
    with pytest.raises(ValueError):
        looks.elegir(ctx.con, l.id, "arriba", None)
    prendas.cambiar_estado(ctx.con, armario["negra"], "archivada")
    assert looks.obtener(ctx.con, l.id).prendas[0] == armario["blanca"]


def test_quitar_la_capa(ctx, armario):
    mia(ctx.con, "americana", "negro", corte="a medida")
    l = look(ctx, AMERICANA, CAMISETA, VAQUERO, BLANCAS)
    assert len(l.prendas) == 4 and len(looks.elegir(ctx.con, l.id, "capa", None).prendas) == 3


def test_al_comprar_lo_que_faltaba_el_look_mejora_solo(ctx, armario):
    l = look(ctx, AMERICANA, CAMISETA, VAQUERO, BLANCAS)
    assert l.falta
    nueva = mia(ctx.con, "americana", "negro", corte="a medida")
    l = looks.obtener(ctx.con, l.id)
    assert nueva in l.prendas and not l.falta


def test_borrar_no_deja_rastro(ctx, armario):
    l = look(ctx, CAMISETA)
    foto = fotos.obtener(ctx.con, l.foto_id)
    fotos.miniatura(foto, 320)
    carpeta = foto.ruta.parent.parent
    looks.borrar(ctx.con, l.id)
    assert not foto.ruta.exists() and not list((carpeta / "derivadas").glob(f"{foto.ruta.stem}*"))
    assert [ctx.con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("looks", "fotos", "trabajos")] == [0, 0, 0]
    with pytest.raises(LookupError):
        looks.obtener(ctx.con, l.id)


def test_borrar_mientras_espera_no_rompe_la_cola(ctx, armario):
    l = looks.recibir(ctx.con, hacer_jpg(), "k")
    ctx.con.execute("UPDATE trabajos SET estado = 'en_curso'")
    looks.borrar(ctx.con, l.id)
    looks.mirar_foto(ctx, l.id)
    assert ctx.ia.llamadas == []


def test_sin_cupo_espera_y_lo_dice(ctx, armario):
    ctx.ia.error = CupoAgotado("Cupo de IA agotado")
    l = looks.recibir(ctx.con, hacer_jpg(), "k")
    vaciar(ctx)
    l = looks.obtener(ctx.con, l.id)
    assert (l.procesado, l.aviso, l.agotado) == (False, "Cupo de IA agotado", False)
    assert trabajos.listar(ctx.con)[0]["estado"] == "pendiente"


def test_la_misma_subida_no_se_duplica(ctx):
    a, b = looks.recibir(ctx.con, hacer_jpg(), "k"), looks.recibir(ctx.con, hacer_jpg(), "k")
    assert a.id == b.id and len(looks.listar(ctx.con)) == 1 and len(trabajos.listar(ctx.con)) == 1


def test_armario_vacio(ctx):
    l = look(ctx, CAMISETA, VAQUERO, BLANCAS)
    assert l.prendas == [] and len(l.falta) == 3


# --- Enlaces ------------------------------------------------------------------

PAGINA = b'<html><head><meta property="og:image" content="/foto.jpg"></head></html>'


def bajar(monkeypatch, respuestas):
    pedidas = []

    def descargar(url):
        pedidas.append(url)
        r = respuestas[url]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(looks.red, "descargar_imagen", descargar)
    return pedidas


def test_enlace_a_una_imagen_y_a_una_pagina(con, monkeypatch):
    bajar(monkeypatch, {"https://x.com/a.jpg": hacer_jpg(), "https://b.com/p": PAGINA, "https://b.com/foto.jpg": hacer_jpg(color="#112233")})
    assert looks.recibir_enlace(con, "https://x.com/a.jpg").enlace == "https://x.com/a.jpg"
    assert looks.recibir_enlace(con, " https://b.com/p ").enlace == "https://b.com/p"
    assert len(looks.listar(con)) == 2


@pytest.mark.parametrize("fallo", [ValueError("La foto no se pudo descargar (403)"), looks.httpx.ConnectTimeout("x"), b"<html>nada</html>", b"\x00\x01"])
def test_enlace_que_no_deja_pide_pegar_la_foto(con, monkeypatch, fallo):
    bajar(monkeypatch, {"https://pinterest.com/pin/1": fallo})
    with pytest.raises(ValueError, match="pégala"):
        looks.recibir_enlace(con, "https://pinterest.com/pin/1")
    assert looks.listar(con) == [] and con.execute("SELECT COUNT(*) FROM fotos").fetchone()[0] == 0


def test_enlace_a_la_red_local_ni_se_intenta(con):
    for url in ("http://x.com/a.jpg", "https://127.0.0.1/a.jpg", "https://192.168.1.1/", "hola"):
        with pytest.raises(ValueError):
            looks.recibir_enlace(con, url)


def test_una_pagina_no_puede_llevar_a_la_red_local(con, monkeypatch):
    real = looks.red.descargar_imagen
    monkeypatch.setattr(looks.red, "descargar_imagen", lambda u: b'<meta property="og:image" content="https://127.0.0.1/a.jpg">' if u == "https://b.com/" else real(u))
    with pytest.raises(ValueError):
        looks.recibir_enlace(con, "https://b.com/")
    assert looks.listar(con) == []


def test_las_tiendas_que_nos_rechazan_no_se_visitan(con, monkeypatch):
    pedidas = bajar(monkeypatch, {})
    for url in ("https://www.zara.com/es/es/look", "https://static.zara.net/a.jpg"):
        with pytest.raises(ValueError, match="pégala"):
            looks.recibir_enlace(con, url)
    assert pedidas == []


# --- Casos sacados de fotos reales de Wikimedia Commons ----------------------------

@pytest.mark.parametrize("medido", ["#1e1e20", "#26201b", "#383d46"])
def test_unas_zapatillas_negras_no_son_unas_botas_marrones_ni_unas_de_correr_turquesa(ctx, armario, monkeypatch, medido):
    """Medido en las fotos: con luz de tarde el negro tira a marrón y con focos, a azul."""
    monkeypatch.setattr(looks.tono, "medir", lambda *a: medido)
    crear(ctx.con, {"tipo": "zapatillas", "tono": "turquesa", "tono_hex": "#76a3ad", "formalidad": 1, "casa": "Madrid"}, "usuario", estado="activa")
    p = pieza(look(ctx, Vista(tipo="zapatillas", papel="calzado", tono="negro", formalidad=2, caja=(10, 10, 90, 90))), "calzado")
    assert (p.prenda_id, p.nivel) == (armario["zapatillas"], "falta")


@pytest.mark.parametrize("medido,esperado", [("#7b706c", "#5b7694"), ("#64798f", "#64798f")])
def test_si_lo_medido_se_aleja_manda_lo_que_ve_la_ia(ctx, monkeypatch, medido, esperado):
    monkeypatch.setattr(looks.tono, "medir", lambda *a: medido)
    l = look(ctx, Vista(tipo="vaquero", papel="abajo", tono="vaquero medio", caja=(10, 10, 90, 90)))
    assert json.loads(ctx.con.execute("SELECT vistas FROM looks WHERE id = ?", (l.id,)).fetchone()[0])[0]["tono_hex"] == esperado


def test_otro_color_no_es_clavado(ctx, armario):
    p = pieza(look(ctx, Vista(tipo="pantalón", papel="abajo", tono="marrón oscuro")), "abajo")
    assert p.prenda_id == armario["vestir"] and p.nivel == "parecida" and p.diferencias == ["en negro en vez de marrón oscuro"]


def test_beige_hace_el_papel_de_camel(ctx, armario):
    beige = mia(ctx.con, "pantalón", "beige", corte="relajado", formalidad=4)
    p = pieza(look(ctx, Vista(tipo="falda", papel="abajo", tono="camel", corte="ancho", formalidad=3)), "abajo")
    assert (p.prenda_id, p.nivel) == (beige, "parecida")


def test_la_maleta_no_es_del_look_y_bajo_una_americana_cerrada_no_se_ve(ctx, armario):
    l = look(ctx, AMERICANA, VAQUERO, BLANCAS, Vista(tipo="otro accesorio", papel="accesorio", tono="antracita"))
    assert l.extras == [] and "no se ve lo de debajo" in l.frase
