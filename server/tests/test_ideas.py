"""Productos concretos para lo que falta. Ni la web ni la IA son de verdad."""
import json
from datetime import date, datetime

import pytest

from app import compras, ideas, prendas
from app.ia.base import CupoAgotado, Producto
from app.tiendas import pagina, red
from app.tiendas.pagina import PaginaCruda, agotada, precio_a_la_vista

from .conftest import hacer_jpg, vaciar

HOY = date.today()
NOMBRE = "Mocasines de ante marrones"
TARDE = datetime(2100, 1, 1)
BIEN = "https://schema.org/InStock"


def ficha(nombre="Mocasín Finero", precio=99, estado=BIEN, imagen="https://tienda.com/ficha.jpg"):
    return json.dumps({"@type": "Product", "name": nombre, "image": imagen, "offers": {"price": precio, "availability": estado}})


class Web:
    """Navegador y descargas de mentira: lo que no esté puesto no existe."""

    def __init__(self):
        self.paginas, self.fotos, self.visitas, self.bajadas = {}, {}, [], []

    def visitar(self, url):
        self.visitas.append(url)
        estado, jsonld, texto = self.paginas.get(url, (404, "", ""))
        return estado, f'<script type="application/ld+json">{jsonld}</script>', texto, url

    def descargar(self, url):
        self.bajadas.append(url)
        if url not in self.fotos:
            raise ValueError("no hay")
        return self.fotos[url]


@pytest.fixture
def web(ctx, monkeypatch):
    w = Web()
    monkeypatch.setattr(red, "comprobar_publica", lambda url: None)
    monkeypatch.setattr(red, "descargar_imagen", w.descargar)
    ctx.navegador = w
    return w


@pytest.fixture
def tienda(ctx, web):
    """Añade un producto que la búsqueda encuentra y cuya página existe."""
    def pon(n, precio=99, pagina=None, estado=200, texto="", url=None, imagen="", **k):
        url = url or f"https://tienda{n}.com/mocasin"
        foto = f"https://tienda{n}.com/{n}.jpg" if imagen == "" else imagen
        ctx.ia.productos.append(Producto(f"Mocasín {n}", f"Tienda {n}", "Suela de goma.", url=url, precio=precio, imagen=foto, **k))
        web.paginas[url] = (estado, pagina or ficha(precio=precio, imagen=foto), texto)
        web.fotos[f"https://tienda{n}.com/{n}.jpg"] = hacer_jpg(color=f"#55{n:02d}2f")
        return url
    return pon


def buscar(ctx, otras=False):
    ideas.pedir(ctx.con, compras.posible(ctx.con, NOMBRE), HOY, otras)
    vaciar(ctx, TARDE)
    return ideas.de(ctx.con, NOMBRE)


def test_de_la_busqueda_a_las_ideas_por_precio_y_con_foto(ctx, tienda):
    prendas.crear(ctx.con, {"nombre": "Chino", "tipo": "chino", "marca": "Mango"}, "usuario", estado="activa")
    tienda(1, 129), tienda(2, 59.95)
    assert ideas.busqueda(ctx.con, NOMBRE, HOY) == "sin_buscar"
    assert ideas.pedir(ctx.con, compras.posible(ctx.con, NOMBRE), HOY) == "buscando" == ideas.busqueda(ctx.con, NOMBRE, HOY)
    r = buscar(ctx)
    assert [(i.nombre, i.precio, i.sola, i.comprobada) for i in r] == [("Mocasín 2", 59.95, True, True), ("Mocasín 1", 129, True, True)]
    assert all(i.foto_id and i.vista == HOY.isoformat() for i in r) and ideas.busqueda(ctx.con, NOMBRE, HOY) == "listo"
    _, que, marcas, evitar, _ = ctx.ia.llamadas[0]
    assert que.startswith(NOMBRE) and "tabaco" in que and marcas == ["Mango"] and evitar == []


def test_pedirlo_dos_veces_busca_una_y_a_los_30_dias_caduca(ctx, tienda):
    tienda(1)
    buscar(ctx), buscar(ctx)
    assert [x[0] for x in ctx.ia.llamadas] == ["productos", "mirar"]
    ctx.con.execute("UPDATE ideas SET vista = '2026-01-01'")
    assert ideas.busqueda(ctx.con, NOMBRE, HOY) == "sin_buscar"
    assert len(buscar(ctx)) == 1 and [x[0] for x in ctx.ia.llamadas].count("productos") == 2


def test_buscar_otras_no_repite_y_quita_las_de_antes_con_su_foto(ctx, tienda):
    url = tienda(1)
    vieja = buscar(ctx)[0]
    fichero = ctx.con.execute("SELECT fichero FROM fotos WHERE id = ?", (vieja.foto_id,)).fetchone()[0]
    ctx.ia.productos.clear()
    tienda(2)
    assert [i.nombre for i in buscar(ctx, otras=True)] == ["Mocasín 2"]
    assert ctx.ia.llamadas[2][3] == [url]
    assert not (ctx.ajustes.datos / "fotos" / fichero).exists() and ctx.con.execute("SELECT COUNT(*) FROM fotos").fetchone()[0] == 1
    with pytest.raises(LookupError):
        ideas.obtener(ctx.con, vieja.id)


def test_si_no_sale_nada_nuevo_se_quedan_las_que_habia(ctx, tienda):
    tienda(1)
    buscar(ctx)
    ctx.ia.productos.clear()
    assert [i.nombre for i in buscar(ctx, otras=True)] == ["Mocasín 1"]


def test_sin_resultados_lo_dice_y_no_vuelve_a_buscar_solo(ctx, web):
    assert buscar(ctx) == [] and ideas.busqueda(ctx.con, NOMBRE, HOY) == "nada"
    buscar(ctx)
    assert len(ctx.ia.llamadas) == 1


def test_fuera_lo_que_ya_no_existe_lo_agotado_y_lo_que_no_es_un_producto(ctx, tienda):
    tienda(1), tienda(2, estado=404), tienda(3, pagina=ficha(estado="http:\\/\\/schema.org\\/OutOfStock")), tienda(4, pagina='{"@type": "Organization", "name": "Portada"}')
    assert [i.nombre for i in buscar(ctx)] == ["Mocasín 1"]


def test_si_la_tienda_no_deja_entrar_no_se_insiste_y_se_nota(ctx, web, tienda):
    url = tienda(1, estado=403)
    i, = buscar(ctx)
    assert not i.comprobada and i.precio == 99 and i.foto_id and web.visitas == [url]


def test_a_las_que_rechazan_ni_se_las_visita_ni_se_les_pide_la_foto(ctx, web, tienda):
    foto = "https://static.zara.net/assets/public/a/02216610707-e1.jpg"
    tienda(1, url="https://www.zara.com/es/es/mocasin-p12216610.html", imagen=foto)
    i, = buscar(ctx)
    assert (i.imagen, i.foto_id, i.sola, i.comprobada) == (foto, None, False, False)
    assert web.visitas == [] == web.bajadas


def test_las_fotos_deciden_fuera_lo_que_no_es_y_mejor_la_que_no_lleva_nadie(ctx, web, tienda):
    tienda(1), tienda(2, pagina=ficha(imagen="https://tienda2.com/con-modelo.jpg"))
    web.fotos["https://tienda2.com/con-modelo.jpg"] = hacer_jpg(color="#112233")
    ctx.ia.miradas = [(False, True), (True, False), (True, True)]
    i, = buscar(ctx)
    assert i.nombre == "Mocasín 2" and i.sola
    assert ctx.con.execute("SELECT clase FROM fotos WHERE id = ?", (i.foto_id,)).fetchone()[0] == "plano"


def test_a_la_que_dice_que_no_no_se_vuelve_y_la_proxima_vez_se_busca_en_otras(ctx, web, tienda):
    for n in (1, 2, 3):
        tienda(n, estado=403, url=f"https://www.cerrada.com/{n}")
    assert len(buscar(ctx)) == ideas.POR_TIENDA and len(web.visitas) == 1
    buscar(ctx, otras=True)
    assert [x[4] for x in ctx.ia.llamadas if x[0] == "productos"] == [[], ["cerrada.com"]]


def test_como_mucho_seis_y_antes_las_que_se_pueden_dibujar(ctx, tienda):
    for n in range(1, 9):
        tienda(n)
    ctx.ia.miradas = [(True, n > 2) for n in range(1, 9)]
    r = buscar(ctx)
    assert len(r) == ideas.MAXIMO and all(i.sola for i in r)


def test_si_todas_llevan_modelo_se_hace_una_en_plano_solo_para_los_outfits(ctx, tienda):
    tienda(1, 50), tienda(2, 80)
    ctx.ia.miradas = [(True, False)] * 2
    una, otra = buscar(ctx)
    plano = ctx.con.execute("SELECT clase, procedencia FROM fotos WHERE id = ?", (una.plano_id,)).fetchone()
    assert tuple(plano) == ("plano", "ia") and una.foto_id != una.plano_id and not una.sola and otra.plano_id is None
    ctx.ia.productos.clear(), tienda(3)
    ctx.ia.miradas = None
    assert [i.plano_id for i in buscar(ctx, otras=True)] == [None]
    assert ctx.con.execute("SELECT COUNT(*) FROM fotos").fetchone()[0] == 1


def test_una_miniatura_no_vale_como_foto(ctx, web, tienda):
    tienda(1)
    web.fotos["https://tienda1.com/1.jpg"] = hacer_jpg((170, 114))
    assert buscar(ctx) == []


@pytest.mark.parametrize("texto,queda", [("405,00 € IVA incluido", 405), ("405 €", 405), ("Antes 1.405,00 €", 334.71), ("40599", 334.71)])
def test_el_precio_a_la_vista_manda_sobre_el_de_los_datos(ctx, tienda, texto, queda):
    tienda(1, 405, pagina=ficha(precio=334.71, imagen="https://tienda1.com/1.jpg"), texto=texto)
    assert buscar(ctx)[0].precio == queda


def test_enlaces_raros_no_llegan_a_la_pantalla(ctx, web, tienda):
    ctx.ia.productos.append(Producto("Mocasín", "X", "", url="javascript:alert(1)", imagen="https://tienda1.com/1.jpg"))
    web.fotos["https://tienda1.com/1.jpg"] = hacer_jpg()
    i, = buscar(ctx)
    assert i.enlace is None and i.nombre == "Mocasín"


def test_la_foto_del_dia_pasa_delante_de_las_busquedas(ctx, tienda):
    from app import trabajos
    ideas.pedir(ctx.con, compras.posible(ctx.con, NOMBRE), HOY)
    trabajos.encolar(ctx.con, "analizar_foto", {}, "dia")
    assert trabajos.tomar(ctx.con, TARDE).tipo == "analizar_foto"


def test_sin_cupo_espera_y_sigue_buscando(ctx):
    ctx.ia.error = CupoAgotado("Cupo de IA agotado")
    ideas.pedir(ctx.con, compras.posible(ctx.con, NOMBRE), HOY)
    from app.trabajador import procesar_uno
    procesar_uno(ctx, datetime.now())
    assert ideas.busqueda(ctx.con, NOMBRE, HOY) == "buscando"


def test_quererla_guarda_datos_y_foto_sin_volver_a_la_tienda(ctx, web, tienda):
    url = tienda(1, 129, marca="Bexley")
    i, = buscar(ctx)
    web.visitas.clear(), web.bajadas.clear()
    r = compras.desear_idea(ctx, i.id)
    p = r.prenda
    assert (p.estado, p.nombre, p.marca, p.precio, p.enlace, p.casa) == ("deseada", "Mocasín 1", "Bexley", 129, url, None) and p.foto_id
    assert compras.desear_idea(ctx, i.id).prenda.id == p.id and web.visitas == [] == web.bajadas
    ctx.ia.productos.clear()
    tienda(2)
    buscar(ctx, otras=True)  # cambian las ideas, y lo que quiere sigue con su foto
    assert prendas.obtener(ctx.con, p.id).foto_id
    from app import fotos
    assert fotos.obtener(ctx.con, p.foto_id).ruta.exists()


def test_posible_sale_del_catalogo_o_de_una_pauta(con):
    assert compras.posible(con, NOMBRE).tipo == "mocasines"
    with pytest.raises(LookupError):
        compras.posible(con, "Traje de luces")


def test_precio_y_disponibilidad():
    assert precio_a_la_vista(59.95, "59,95 €") and precio_a_la_vista(59.95, "desde 59.95") and not precio_a_la_vista(59.95, "159,95 €")
    assert not agotada(PaginaCruda("x")) and not agotada(PaginaCruda("x", [ficha(estado="OutOfStock"), ficha()])) and agotada(PaginaCruda("x", [ficha(estado="SoldOut")]))


def test_se_acaba_una_antes_de_empezar_la_siguiente(ctx, tienda):
    tienda(1)
    for nombre in (NOMBRE, "Chino verde oliva"):
        ideas.pedir(ctx.con, compras.posible(ctx.con, nombre), HOY)
    vaciar(ctx, TARDE)
    assert [x[0] for x in ctx.ia.llamadas] == ["productos", "mirar"] * 2
