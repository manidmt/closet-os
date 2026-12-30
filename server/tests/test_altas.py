import dataclasses
import json
from pathlib import Path

import pytest
from PIL import Image

from app import altas, fotos, prendas
from app.ia.base import Analisis, CupoAgotado, FalloIA, Vista
from app.tiendas import mango, red
from app.tiendas.ficha import FichaTienda
from app.tiendas.pagina import PaginaCruda
from app.tono import distancia

from .conftest import hacer_jpg, prenda_sobre_fondo, vaciar

E1 = "https://static.zara.net/assets/public/a/b/04514106505-e1/04514106505-e1.jpg?w=560"
P1 = "https://static.zara.net/assets/public/a/c/04514106505-p/04514106505-p.jpg?w=560"
FICHA = FichaTienda("Zara", "4860/106", "505", "Pantalón balloon fit estructura", 29.95, "98% algodón, 2% elastano", "Bolsillos", "https://www.zara.com/es/es/x-p04860106.html", [(E1, "plano"), (P1, "puesta")])
VISTA = Vista(tipo="pantalón", papel="abajo", tono="caqui", corte="recto", tejido="sarga", grosor="medio", logo="ninguno", formalidad=2, temporadas=["otoño"], caja=(25, 20, 75, 90))


@pytest.fixture(autouse=True)
def sin_red(monkeypatch):
    """Nada sale a internet; se apunta lo que se intentaría bajar."""
    pedidas = []

    def descargar(url):
        pedidas.append(url)
        return prenda_sobre_fondo("#43392c")
    monkeypatch.setattr(red, "descargar_imagen", descargar)
    return pedidas


def test_zara_busca_ficha_y_deja_fotos_para_el_navegador(ctx, sin_red):
    ctx.ia.fichas["4860/106"] = FICHA
    r = altas.desde_texto(ctx, "4860/106/505")
    assert r.siguiente == "esperar" and r.prenda.estado == "borrador"
    vaciar(ctx)
    p = prendas.obtener(ctx.con, r.prenda.id)
    assert (p.nombre, p.corte, p.tejido, p.precio, p.casa) == ("Pantalón balloon fit estructura", "balloon", "algodón", 29.95, "Madrid")
    assert p.origenes["corte"] == "tienda"
    assert p.fotos_pendientes == [[E1, "plano"], [P1, "puesta"]]
    assert sin_red == []
    assert altas.situacion(ctx.con, p.id).siguiente == "bajar_fotos"


def test_zara_no_encontrada_pide_foto(ctx):
    r = altas.desde_texto(ctx, "5644/012")
    vaciar(ctx)
    s = altas.situacion(ctx.con, r.prenda.id)
    assert s.siguiente == "pedir_foto" and "searchTerm=5644%2F012" in s.enlace and "No he encontrado" in s.prenda.aviso


def test_zara_sin_color_lo_avisa(ctx):
    ctx.ia.fichas["4860/106"] = FICHA
    r = altas.desde_texto(ctx, "https://www.zara.com/es/es/pantalon-p04860106.html?v1=12345678")
    vaciar(ctx)
    p = prendas.obtener(ctx.con, r.prenda.id)
    assert p.referencia == "4860/106" and "color" in p.aviso


def test_foto_del_navegador_completa_el_borrador(ctx):
    ctx.ia.fichas["4860/106"] = FICHA
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "4860/106/505").prenda.id
    vaciar(ctx)
    altas.foto_de_tienda(ctx, pid, P1, hacer_jpg())
    primera = prendas.obtener(ctx.con, pid).foto_id
    p = altas.foto_de_tienda(ctx, pid, E1, prenda_sobre_fondo("#43392c"))
    assert p.fotos_pendientes == [] and p.foto_id != primera and fotos.obtener(ctx.con, p.foto_id).clase == "plano"
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    assert distancia(p.tono_hex, "#43392c") < 4 and (p.tono, p.origenes["tono"]) == ("caqui oscuro", "tienda")
    assert (p.tipo, p.papel, p.corte, p.formalidad) == ("pantalón", "abajo", "balloon", 2)      # el corte de la tienda manda
    assert altas.situacion(ctx.con, pid).siguiente == "completa"


DAM = "https://dam.elcorteingles.es/producto/www-001004913601243-00.jpg"
FICHA_ECI = FichaTienda("El Corte Inglés", "001004913601243", None, "Jersey liso - Dustin", None, "95 % Algodón, 5 % Cashmere", None, "https://www.elcorteingles.es/moda-hombre/A58121799/", [(DAM, "puesta")])
PEDIDO = {"nombre": "Jersey media cremallera algodón-cashmere", "tipo": "jersey", "talla": "M", "fecha_compra": "2026-10-01"}


def test_alta_desde_un_pedido(ctx, sin_red):
    ctx.ia.fichas["001004913601243"] = FICHA_ECI
    pid = altas.desde_texto(ctx, "001004913601243005", datos=PEDIDO, color="marrón claro").prenda.id
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    assert (p.marca, p.nombre, p.papel, p.talla, p.fecha_compra, p.tejido) == ("El Corte Inglés", PEDIDO["nombre"], "arriba", "M", "2026-10-01", "algodón")
    assert (p.tono, p.tono_hex, p.origenes["tono"], p.origenes["talla"]) == ("marrón claro", None, "foto", "usuario")
    assert p.fotos_pendientes == [[DAM, "puesta"]] and p.aviso is None and sin_red == []       # la referencia ya lleva el color
    assert ("ficha", "001004913601243", None, "Jersey media cremallera algodón-cashmere, marrón claro") in ctx.ia.llamadas


def test_el_color_del_pedido_cede_ante_el_medido(ctx):
    ctx.ia.fichas["001004913601243"] = FICHA_ECI
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "001004913601243005", datos=PEDIDO, color="marrón claro").prenda.id
    vaciar(ctx)
    altas.foto_de_tienda(ctx, pid, DAM, prenda_sobre_fondo("#43392c"))
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    assert p.tono == "caqui oscuro" and p.nombre == PEDIDO["nombre"] and p.tipo == "jersey"


def test_corte_y_lana_salen_del_nombre_y_la_composicion(ctx):
    pid = altas.desde_texto(ctx, "Pull&Bear 7230/545", datos={"nombre": "Camiseta STWD boxy"}).prenda.id
    p = prendas.obtener(ctx.con, pid)
    assert (p.corte, p.origenes["corte"]) == ("boxy", "tienda")
    assert [altas._tejido(c) for c in ("100 % Lambswool", "60% cashmere, 40% algodón", "100% merino")] == ["lana", "cachemira", "lana"]


def test_alta_con_datos_malos_no_deja_borrador(ctx):
    with pytest.raises(ValueError, match="fecha_compra"):
        altas.desde_texto(ctx, "Pull&Bear 7232/542", datos={"fecha_compra": "26 nov"})
    assert prendas.buscar(ctx.con, estado=None) == []


def test_enlace_de_pull_and_bear_es_su_referencia(ctx):
    p = altas.desde_texto(ctx, "https://www.pullandbear.com/es/camiseta-stwd-l07232542?colorId=401").prenda
    assert (p.marca, p.referencia, p.codigo_color) == ("Pull&Bear", "7232/542", "401")
    vaciar(ctx)
    s = altas.situacion(ctx.con, p.id)
    assert s.siguiente == "pedir_foto" and s.enlace.startswith("https://www.pullandbear.com")


def test_repetida_de_otra_tienda_no_se_confunde(ctx):
    prendas.crear(ctx.con, {"marca": "Zara", "referencia": "7232/542"}, "tienda", estado="activa")
    assert altas.desde_texto(ctx, "Pull&Bear 7232/542").ya_existe == []


def test_foto_no_pendiente_se_rechaza(ctx, jpg):
    p = prendas.crear(ctx.con, {"nombre": "X"}, "tienda")
    with pytest.raises(ValueError):
        altas.foto_de_tienda(ctx, p.id, "https://otra.com/x.jpg", jpg)


def test_mango_sin_color_ofrece_colores(ctx, monkeypatch):
    monkeypatch.setattr(mango, "colores", lambda ref: ["99", "56", "05"])
    r = altas.desde_texto(ctx, "87070616")
    assert (r.siguiente, r.prenda, [c[0] for c in r.colores]) == ("elegir_color", None, ["99", "56", "05"])
    assert "87070616-99-002" in r.colores[0][1]


def test_mango_sin_fotos_crea_borrador_y_pide_foto(ctx, monkeypatch):
    monkeypatch.setattr(mango, "colores", lambda ref: [])
    r = altas.desde_texto(ctx, "87070616")
    assert r.siguiente == "pedir_foto" and r.prenda.referencia == "87070616"


def test_mango_con_color_baja_fotos_y_prefiere_el_tejido_para_el_tono(ctx, monkeypatch, sin_red):
    monkeypatch.setattr(mango, "ficha", lambda ref, c: FichaTienda("Mango", ref, c, fotos=[("https://m/002", "puesta"), ("https://m/020", "tejido")]))
    monkeypatch.setattr(red, "descargar_imagen", lambda u: hacer_jpg(color="#1f2a44" if u.endswith("020") else "#ffffff"))
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "87070616-56").prenda.id
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    assert p.tono == "azul marino" and fotos.obtener(ctx.con, p.foto_id).clase == "puesta"
    assert p.nombre == "Pantalón recto azul marino" and p.origenes["nombre"] == "foto"


class NavegadorBloqueado:
    def visitar(self, url):
        return 403, "", "", url


def test_enlace_bloqueado_pide_foto(ctx, monkeypatch):
    monkeypatch.setattr(red, "comprobar_publica", lambda u: None)
    ctx.navegador = NavegadorBloqueado()
    pid = altas.desde_texto(ctx, "https://www2.hm.com/es_es/productpage.123.html").prenda.id
    vaciar(ctx)
    s = altas.situacion(ctx.con, pid)
    assert s.siguiente == "pedir_foto" and s.prenda.enlace.startswith("https://www2.hm.com") and "no deja" in s.prenda.aviso
    assert [t for t in ctx.con.execute("SELECT * FROM trabajos WHERE estado = 'error'")] == []


def test_texto_que_no_es_nada_se_rechaza(ctx):
    with pytest.raises(ValueError, match="referencia"):
        altas.desde_texto(ctx, "pantalón negro")
    assert prendas.buscar(ctx.con, estado=None) == []


def test_repetida_avisa_y_se_puede_forzar(ctx):
    p = prendas.crear(ctx.con, {"nombre": "A", "marca": "Zara", "referencia": "4860/106", "codigo_color": "505"}, "tienda", estado="activa")
    r = altas.desde_texto(ctx, "4860/106/505")
    assert ([x.id for x in r.ya_existe], r.prenda) == ([p.id], None)
    assert altas.desde_texto(ctx, "4860/106/800").prenda
    assert altas.desde_texto(ctx, "4860/106/505", forzar=True).prenda.id != p.id


def test_pagina_del_marcador_crea_borrador(ctx, sin_red):
    p = PaginaCruda(**json.loads((Path(__file__).parent / "datos" / "zara_4860106.json").read_text()))
    r = altas.desde_pagina(ctx, p)
    assert r.siguiente == "bajar_fotos" and r.prenda.composicion == "98% algodón, 2% elastano" and "-e1" in r.prenda.fotos_pendientes[0][0]
    assert altas.desde_pagina(ctx, p).ya_existe[0].id == r.prenda.id


def test_pagina_de_otra_tienda_baja_las_fotos_en_el_servidor(ctx, sin_red):
    p = PaginaCruda("https://t.com/x", [json.dumps({"@type": "Product", "name": "Jersey", "image": ["https://t.com/1.jpg"]})])
    pid = altas.desde_pagina(ctx, p).prenda.id
    vaciar(ctx)
    assert sin_red == ["https://t.com/1.jpg"] and prendas.obtener(ctx.con, pid).foto_id
    assert altas.desde_pagina(ctx, p).ya_existe


def test_etiqueta_completa_prenda_existente(ctx, jpg):
    p = prendas.crear(ctx.con, {"nombre": "Polo", "composicion": "poliéster"}, "foto")
    ctx.ia.analisis["etiqueta"] = Analisis([], marca="Zara", referencia="4860/106", codigo_color="505", talla="M", composicion="100% algodón")
    f = fotos.guardar(ctx.con, jpg, "etiqueta", "mia")
    assert altas.desde_foto(ctx, f.id, "etiqueta", p.id).prenda.id == p.id
    vaciar(ctx)
    p = prendas.obtener(ctx.con, p.id)
    assert (p.composicion, p.origenes["composicion"], p.talla, p.referencia) == ("100% algodón", "etiqueta", "M", "4860/106")
    assert ("ficha", "4860/106", "505") in ctx.ia.llamadas and p.foto_id is None


def test_foto_de_prenda_se_recorta(ctx):
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    f = fotos.guardar(ctx.con, prenda_sobre_fondo("#43392c", (1000, 1000)), "puesta", "mia")
    pid = altas.desde_foto(ctx, f.id, "prenda").prenda.id
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    principal = fotos.obtener(ctx.con, p.foto_id)
    assert Image.open(principal.ruta).size == (540, 740) and principal.procedencia == "mia"
    assert f.ruta.exists() and p.origenes["tono"] == "foto"


def test_captura_recorta_la_prenda(ctx):
    ctx.ia.analisis["captura"] = Analisis([VISTA], nombre="PANTALÓN BALLOON", marca="Zara", composicion="98% algodón")
    f = fotos.guardar(ctx.con, prenda_sobre_fondo("#43392c", (1000, 1000)), "puesta", "tienda")
    pid = altas.desde_foto(ctx, f.id, "captura").prenda.id
    vaciar(ctx)
    p = prendas.obtener(ctx.con, pid)
    assert fotos.obtener(ctx.con, p.foto_id).procedencia == "tienda" and Image.open(fotos.obtener(ctx.con, p.foto_id).ruta).size == (540, 740)
    assert (p.nombre, p.corte, p.origenes["composicion"]) == ("Pantalón balloon", "balloon", "tienda")


def test_foto_donde_no_se_ve_prenda_avisa(ctx, jpg):
    pid = altas.desde_foto(ctx, fotos.guardar(ctx.con, jpg, "puesta", "mia").id, "prenda").prenda.id
    vaciar(ctx)
    s = altas.situacion(ctx.con, pid)
    assert s.siguiente == "completa" and "no reconoce" in s.prenda.aviso and s.prenda.foto_id     # se puede rellenar a mano


@pytest.mark.parametrize("error", [CupoAgotado("Cupo de IA agotado"), FalloIA("no va")])
def test_si_la_ia_falla_la_foto_queda_puesta(ctx, jpg, error):
    ctx.ia.error = error
    pid = altas.desde_foto(ctx, fotos.guardar(ctx.con, jpg, "puesta", "mia").id, "prenda").prenda.id
    assert prendas.obtener(ctx.con, pid).foto_id
    vaciar(ctx)
    assert altas.situacion(ctx.con, pid).siguiente == "completa"


def test_imagen_ia_no_cambia_datos_ni_la_principal(ctx, jpg):
    p = prendas.crear(ctx.con, {"nombre": "Balloon", "corte": "balloon", "tono": "caqui", "tono_hex": "#7d7558"}, "tienda")
    altas.elegir_foto(ctx.con, p.id, fotos.guardar(ctx.con, jpg, "puesta", "mia", p.id).id)
    antes = prendas.obtener(ctx.con, p.id)
    altas.pedir_plano(ctx, p.id)
    vaciar(ctx)
    assert dataclasses.replace(prendas.obtener(ctx.con, p.id), foto_outfit_id=antes.foto_outfit_id) == antes
    ia = [f for f in fotos.de_prenda(ctx.con, p.id) if f.procedencia == "ia"]
    assert len(ia) == 1
    altas.elegir_foto(ctx.con, p.id, ia[0].id)
    altas.pedir_plano(ctx, p.id)                       # otra versión: parte de la foto real, no de la generada
    vaciar(ctx)
    despues = prendas.obtener(ctx.con, p.id)
    assert (despues.tono_hex, despues.corte, despues.foto_id) == ("#7d7558", "balloon", ia[0].id)
    assert len(fotos.de_prenda(ctx.con, p.id)) == 3


def test_no_se_elige_la_foto_de_otra_prenda(ctx, jpg):
    a, b = (prendas.crear(ctx.con, {"nombre": n}, "usuario") for n in "ab")
    with pytest.raises(ValueError):
        altas.elegir_foto(ctx.con, a.id, fotos.guardar(ctx.con, jpg, "puesta", "mia", b.id).id)


def test_repetir_un_trabajo_no_duplica_fotos(ctx, monkeypatch):
    monkeypatch.setattr(mango, "ficha", lambda ref, c: FichaTienda("Mango", ref, c, fotos=[("https://m/002", "puesta")]))
    pid = altas.desde_texto(ctx, "87070616-56").prenda.id
    vaciar(ctx)
    ctx.con.execute("UPDATE trabajos SET estado = 'pendiente', intentos = 0")
    vaciar(ctx)
    assert len(fotos.de_prenda(ctx.con, pid)) == 1


def test_reenviar_una_foto_ya_analizada_no_crea_otra_prenda(ctx):
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    f = fotos.guardar(ctx.con, prenda_sobre_fondo("#43392c"), "puesta", "mia", clave="k")
    pid = altas.desde_foto(ctx, f.id, "prenda").prenda.id
    vaciar(ctx)
    assert altas.desde_foto(ctx, f.id, "prenda").prenda.id == pid


def test_la_lista_dice_si_la_foto_es_de_ia(ctx, jpg):
    p = prendas.crear(ctx.con, {"nombre": "A"}, "usuario", estado="activa")
    f = fotos.guardar(ctx.con, jpg, "plano", "ia", p.id)
    assert prendas.buscar(ctx.con)[0].foto_procedencia is None
    altas.elegir_foto(ctx.con, p.id, f.id)
    assert prendas.buscar(ctx.con)[0].foto_procedencia == "ia"


def test_una_foto_pegada_se_analiza_ya_y_deja_pegar_las_demas(ctx):
    ctx.ia.fichas["4860/106"] = FICHA
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "4860/106/505").prenda.id
    vaciar(ctx)
    foto = prenda_sobre_fondo("#43392c")
    assert altas.foto_de_tienda(ctx, pid, E1, foto, pegada=True).fotos_pendientes == [[P1, "puesta"]]
    vaciar(ctx)
    assert prendas.obtener(ctx.con, pid).tipo == "pantalón"
    with pytest.raises(ValueError, match="ya la tienes"):  # se ha pegado sin copiar la otra
        altas.foto_de_tienda(ctx, pid, P1, foto, pegada=True)
    assert altas.foto_de_tienda(ctx, pid, P1, prenda_sobre_fondo("#463b2e"), pegada=True).fotos_pendientes == []
    vaciar(ctx)
    assert altas.situacion(ctx.con, pid).siguiente == "completa" and len(fotos.de_prenda(ctx.con, pid)) == 2


def test_el_tono_sale_de_todas_las_fotos(ctx):
    """Una foto quemada, aunque sea la principal, no decide el color."""
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "Pull&Bear 7230/545").prenda.id
    vaciar(ctx)
    for hexa in ("#6b6050", "#43392c", "#453b2e"):
        altas.foto_pegada(ctx, pid, prenda_sobre_fondo(hexa))
    vaciar(ctx)
    assert distancia(prendas.obtener(ctx.con, pid).tono_hex, "#453b2e") < 4


def test_una_foto_donde_la_ia_mira_otra_prenda_no_cuenta(ctx):
    pid = altas.desde_texto(ctx, "Pull&Bear 7230/545", datos={"tipo": "camiseta"}).prenda.id
    vaciar(ctx)
    ctx.ia.analisis["prenda"] = Analisis([VISTA])  # un pantalón
    altas.foto_pegada(ctx, pid, prenda_sobre_fondo("#43392c"))
    otra = altas.foto_pegada(ctx, pid, prenda_sobre_fondo("#c0272d"))
    vaciar(ctx)
    assert [f["tono_hex"] is None for f in ctx.con.execute("SELECT tono_hex FROM fotos WHERE prenda_id = ? ORDER BY id", (otra.id,))] == [False, True]


def test_buscar_mas_fotos_anade_solo_las_nuevas(ctx):
    ctx.ia.fichas["4860/106"] = dataclasses.replace(FICHA, fotos=[(P1, "puesta")])
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "4860/106/505").prenda.id
    vaciar(ctx)
    altas.foto_de_tienda(ctx, pid, P1, hacer_jpg())
    ctx.ia.fichas["4860/106"] = FICHA
    altas.pedir_mas_fotos(ctx, pid)
    vaciar(ctx)
    assert prendas.obtener(ctx.con, pid).fotos_pendientes == [[E1, "plano"]]
    altas.pedir_mas_fotos(ctx, pid)  # se puede volver a pedir
    vaciar(ctx)
    assert prendas.obtener(ctx.con, pid).fotos_pendientes == [[E1, "plano"]]
    with pytest.raises(ValueError, match="referencia"):
        altas.pedir_mas_fotos(ctx, prendas.crear(ctx.con, {"nombre": "x"}, "usuario").id)


def test_mide_tambien_la_principal_analizada_antes_de_guardar_tonos(ctx):
    ctx.ia.analisis["prenda"] = Analisis([VISTA])
    pid = altas.desde_texto(ctx, "Pull&Bear 7230/545").prenda.id
    altas.foto_pegada(ctx, pid, prenda_sobre_fondo("#43392c"))
    vaciar(ctx)
    ctx.con.execute("UPDATE fotos SET tono_hex = NULL, visto = NULL")  # como venían de la versión anterior
    altas.foto_pegada(ctx, pid, prenda_sobre_fondo("#453b2e"))
    vaciar(ctx)
    assert ctx.con.execute("SELECT COUNT(*) FROM fotos WHERE tono_hex IS NOT NULL").fetchone()[0] == 2


def test_el_plano_parte_de_las_fotos_reales_de_la_prenda(ctx):
    p = prendas.crear(ctx.con, {"nombre": "Gabardina"}, "tienda")
    ids = [fotos.guardar(ctx.con, prenda_sobre_fondo(c), "puesta", "mia", p.id).id for c in ("#43392c", "#53493c", "#63594c", "#73695c", "#83796c")]
    fotos.guardar(ctx.con, prenda_sobre_fondo("#112233"), "etiqueta", "mia", p.id)
    fotos.guardar(ctx.con, prenda_sobre_fondo("#445566"), "plano", "ia", p.id)
    altas.elegir_foto(ctx.con, p.id, ids[4])
    altas.pedir_plano(ctx, p.id)
    vaciar(ctx)
    assert next(x for x in ctx.ia.llamadas if x[0] == "plano")[2] == 4   # ni la etiqueta ni la que ya hizo la IA


def test_el_nombre_visto_en_plano_pesa_como_su_medida(ctx):
    # Jersey de El Corte Inglés: puesto lo ve topo, visón y malva; en plano, beige
    p = prendas.crear(ctx.con, {"nombre": "Jersey"}, "tienda")
    medidas = [("puesta", "#917675", "topo"), ("puesta", "#8c7271", "visón"), ("plano", "#b8a697", "beige"), ("tejido", "#bba99b", None)]
    ids = [fotos.guardar(ctx.con, prenda_sobre_fondo(c), clase, "tienda", p.id).id for clase, c, _ in medidas]
    for i, (_, c, visto) in zip(ids, medidas):
        ctx.con.execute("UPDATE fotos SET tono_hex = ?, visto = ? WHERE id = ?", (c, visto, i))
    ultima = fotos.guardar(ctx.con, prenda_sobre_fondo("#7e6566"), "puesta", "tienda", p.id)
    altas._medir_tono(ctx, ultima, None, "malva")
    assert prendas.obtener(ctx.con, p.id).tono == "beige"


def test_mientras_se_hace_el_plano_el_borrador_no_dice_que_busca_datos(ctx):
    p = prendas.crear(ctx.con, {"nombre": "Cortavientos"}, "foto")
    f = fotos.guardar(ctx.con, prenda_sobre_fondo("#c0272d"), "puesta", "mia", p.id)
    altas.elegir_foto(ctx.con, p.id, f.id)
    altas.pedir_plano(ctx, p.id)
    assert altas.situacion(ctx.con, p.id).siguiente == "completa"
