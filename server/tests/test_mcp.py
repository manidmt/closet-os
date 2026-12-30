import asyncio
import io
import json
from base64 import b64decode
from datetime import date

import pytest
from PIL import Image

from app import fotos, looks, prendas
from app.ia.base import Analisis, Vista
from app.mcp_server import crear_servidor

from .conftest import hacer_jpg, vaciar


@pytest.fixture
def usar(ctx):
    servidor = crear_servidor(ctx.ajustes)

    def llamar(herramienta, **datos):
        r = asyncio.run(servidor.call_tool(herramienta, datos))
        partes = r.content if hasattr(r, "content") else r
        partes = partes[0] if isinstance(partes, tuple) else partes
        return [json.loads(p.text) if p.type == "text" else p for p in partes]
    llamar.servidor = servidor
    return llamar


def test_lista_exacta_de_herramientas(usar):
    lista = asyncio.run(usar.servidor.list_tools())
    lista = getattr(lista, "tools", lista)
    lectura = {t.name for t in lista if t.annotations and t.annotations.read_only_hint}
    assert {t.name for t in lista} == {"buscar_prendas", "ver_prenda", "crear_prenda", "editar_prenda", "registrar_outfit", "historial", "estadisticas", "outfits_sugeridos", "proponer_outfit",
                                         "ver_semana", "planificar_outfit", "ver_maleta", "hacer_maleta", "looks_guardados", "copiar_look", "resumen_de_ropa",
                                         "me_lo_compro", "que_me_falta", "ver_estilo", "guardar_estilo"}
    assert lectura == {"buscar_prendas", "ver_prenda", "historial", "estadisticas", "outfits_sugeridos", "ver_semana", "ver_maleta", "looks_guardados", "resumen_de_ropa", "que_me_falta", "ver_estilo"}


def test_buscar_devuelve_lo_justo(usar, ctx):
    prendas.crear(ctx.con, {"nombre": "Balloon caqui", "tipo": "pantalón", "tono": "caqui"}, "usuario", estado="activa")
    r = usar("buscar_prendas", texto="balloon")[0]
    assert r["total"] == 1 and r["prendas"][0]["nombre"] == "Balloon caqui" and "origenes" not in r["prendas"][0] and "corte" not in r["prendas"][0]


def test_registrar_sin_confirmar_no_suma_usos(usar, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Balloon"}, "usuario", estado="activa")
    assert usar("registrar_outfit", fecha="2026-12-30", prenda_ids=[p.id])[0]["estado"] == "por_confirmar"
    assert prendas.obtener(ctx.con, p.id).usos == 0
    usar("registrar_outfit", fecha="2026-12-30", prenda_ids=[p.id], confirmado=True)
    assert prendas.obtener(ctx.con, p.id).usos == 1
    assert usar("historial", desde="2026-12-01", hasta="2026-12-31")[0]["dias"][0]["prendas"][0]["nombre"] == "Balloon"


def test_editar_respeta_vocabulario(usar, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Balloon"}, "usuario")
    with pytest.raises(Exception, match="balloon"):
        usar("editar_prenda", prenda_id=p.id, cambios={"corte": "skinny"})
    r = usar("editar_prenda", prenda_id=p.id, cambios={"corte": "balloon", "estado": "activa"})[0]
    assert (r["corte"], r["estado"]) == ("balloon", "activa")
    assert prendas.obtener(ctx.con, p.id).origenes["corte"] == "usuario"


def test_ver_prenda_devuelve_imagen_reducida(usar, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Balloon"}, "usuario")
    assert len(usar("ver_prenda", prenda_id=p.id)) == 1
    prendas.anotar(ctx.con, p.id, {"foto_id": fotos.guardar(ctx.con, hacer_jpg((2000, 3000)), "plano", "ia", p.id).id})
    datos, imagen = usar("ver_prenda", prenda_id=p.id)
    assert Image.open(io.BytesIO(b64decode(imagen.data))).size[0] == 960 and datos["foto_generada_por_ia"] is True


def test_crear_por_referencia_encola(usar, ctx):
    r = usar("crear_prenda", texto="4860/106/505")[0]
    assert r["siguiente"] == "esperar" and r["prenda"]["estado"] == "borrador"
    prendas.cambiar_estado(ctx.con, r["prenda"]["id"], "activa")
    assert usar("crear_prenda", texto="4860/106/505")[0]["ya_existe"][0]["id"] == r["prenda"]["id"]


def test_estadisticas(usar, ctx):
    a = prendas.crear(ctx.con, {"nombre": "A", "tipo": "polo", "casa": "Pueblo"}, "usuario", estado="activa")
    prendas.crear(ctx.con, {"nombre": "B", "tipo": "pantalón", "casa": "Madrid"}, "usuario", estado="activa")
    usar("registrar_outfit", fecha="2026-12-30", prenda_ids=[a.id], confirmado=True)
    r = usar("estadisticas", sin_usar_desde="2026-12-01")[0]
    assert r["por_papel"] == {"arriba": 1, "abajo": 1} and r["por_casa"] == {"Pueblo": 1, "Madrid": 1}
    assert r["mas_usadas"][0]["nombre"] == "A" and [p["nombre"] for p in r["sin_usar"]] == ["B"]


def test_looks_y_resumen(usar, ctx):
    p = prendas.crear(ctx.con, {"nombre": "Polo", "tipo": "polo", "tono": "negro", "casa": "Madrid", "precio": 20}, "usuario", estado="activa")
    ctx.ia.analisis["look"] = Analisis([Vista(tipo="polo", papel="arriba", tono="negro")], nombre="Polo negro", personas=1)
    looks.recibir(ctx.con, hacer_jpg(), "k")
    vaciar(ctx)
    pieza = usar("looks_guardados")[0]["looks"][0]["piezas"][0]
    assert (pieza["nombre"], pieza["parecido"], pieza["en_la_foto"]["tono"]) == ("Polo", "igual", "negro")
    usar("registrar_outfit", fecha=date.today().isoformat(), prenda_ids=[p.id], confirmado=True)
    r = usar("resumen_de_ropa")[0]
    assert (r["dias"], r["coste"][0]["nombre"], r["coste"][0]["por_uso"], r["olvidadas"]) == (1, "Polo", 20, None)
    with pytest.raises(Exception, match="https"):
        usar("copiar_look", enlace="http://x.com/a.jpg")


def test_me_lo_compro_guarda_como_deseada_y_contesta(usar, ctx):
    for nombre, tipo in (("Camiseta", "camiseta"), ("Botas", "botas"), ("Vaquero", "vaquero")):
        prendas.crear(ctx.con, {"nombre": nombre, "tipo": tipo, "tono": "negro"}, "usuario", estado="activa")
    r = usar("me_lo_compro", texto="4860/106/505")[0]
    assert r["valor"] == "pendiente" and r["prenda"]["estado"] == "deseada"
    prendas.actualizar(ctx.con, r["prenda"]["id"], {"tipo": "vaquero", "tono": "negro"}, "usuario")
    r = usar("me_lo_compro", prenda_id=r["prenda"]["id"])[0]
    assert r["valor"] == "no" and r["parecidas"][0]["nombre"] == "Vaquero"
    assert usar("buscar_prendas")[0]["total"] == 3 and usar("estadisticas")[0]["total"] == 3
    with pytest.raises(Exception, match="uno de los dos"):
        usar("me_lo_compro")


def test_que_me_falta_y_estilos(usar, ctx):
    for nombre, tipo in (("Camiseta", "camiseta"), ("Jersey", "jersey"), ("Vaquero", "vaquero")):
        prendas.crear(ctx.con, {"nombre": nombre, "tipo": tipo, "tono": "negro", "tejido": "lana"}, "usuario", estado="activa")
    assert usar("que_me_falta")[0]["huecos"][0]["zona"] == "No tienes calzado."
    e = usar("ver_estilo")[0]
    assert e["pauta"]["propuesta"] is True and {x["nombre"] for x in e["tienes"]} == {"Camiseta", "Jersey", "Vaquero"} and e["falta"]
    assert usar("guardar_estilo", nombre="Old money", texto="", si={"tipo": ["camiseta"]}, no={})[0]["propuesta"] is False
