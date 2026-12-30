import dataclasses
from datetime import date, datetime

import pytest
from PIL import Image

from app import fotos, outfits, prendas, trabajos
from app.ia.base import Analisis, CupoAgotado, Veredicto, Vista
from app.outfits import Decision

from .conftest import exif_con, hacer_jpg, prenda_sobre_fondo, vaciar

HOY, AYER = date(2026, 12, 30), date(2026, 12, 29)
PANTALON = Vista(tipo="pantalón", papel="abajo", tono="caqui oscuro", caja=(25, 20, 75, 90))
CAMISETA = Vista(tipo="camiseta", papel="arriba", tono="blanco óptico", visibilidad="tapada", caja=None)


@pytest.fixture
def pantalon(con, jpg):
    p = prendas.crear(con, {"nombre": "Balloon", "tipo": "pantalón", "tono_hex": "#4d4636", "casa": "Madrid"}, "usuario", estado="activa")
    con.execute("UPDATE prendas SET foto_id = ? WHERE id = ?", (fotos.guardar(con, jpg, "plano", "tienda", p.id).id, p.id))
    return p


@pytest.fixture
def dia(ctx, pantalon):
    """Foto de hoy con el pantalón reconocido y una camiseta tapada, ya procesada."""
    ctx.ia.analisis["dia"] = Analisis([PANTALON, CAMISETA])
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.9, [pantalon.id])]
    o = outfits.recibir_foto(ctx.con, prenda_sobre_fondo("#4d4636"), "k", HOY)
    vaciar(ctx)
    return outfits.obtener(ctx.con, o.id)


def usos(ctx, p):
    return prendas.obtener(ctx.con, p.id).usos


def test_la_fecha_sale_del_exif(con):
    o = outfits.recibir_foto(con, hacer_jpg(exif=exif_con(cuando=AYER)), "k", HOY)
    assert (o.fecha, o.estado) == (AYER, "por_confirmar")


@pytest.mark.parametrize("cuando", [None, date(2027, 1, 15), date(1980, 1, 1)])
def test_sin_fecha_creible_usa_hoy(con, cuando):
    assert outfits.recibir_foto(con, hacer_jpg(exif=cuando and exif_con(cuando=cuando)), "k", HOY).fecha == HOY


def test_foto_repetida_no_duplica(ctx, jpg):
    assert outfits.recibir_foto(ctx.con, jpg, "k", HOY).id == outfits.recibir_foto(ctx.con, jpg, "k", HOY).id
    assert ctx.con.execute("SELECT COUNT(*) FROM trabajos").fetchone()[0] == 1


def test_procesa_y_propone(dia, pantalon):
    pan, cam = dia.detecciones
    assert (pan.propuesta_id, pan.marcada, pan.candidatas) == (pantalon.id, True, [pantalon.id])
    assert (cam.propuesta_id, cam.marcada, cam.vista["visibilidad"]) == (None, False, "tapada")
    assert dia.procesado


def test_lo_tapado_no_gasta_ia(ctx, dia):
    assert [l[0] for l in ctx.ia.llamadas] == ["analizar", "emparejar"]


def test_nada_cuenta_hasta_confirmar(ctx, dia, pantalon):
    assert usos(ctx, pantalon) == 0
    o = outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "mia", pantalon.id), Decision(dia.detecciones[1].id, "saltar")])
    assert o.estado == "puesto" and o.prendas == [pantalon.id] and usos(ctx, pantalon) == 1


def test_confirmar_dos_veces_no_duplica(ctx, dia, pantalon):
    decisiones = [Decision(dia.detecciones[0].id, "mia", pantalon.id), Decision(dia.detecciones[1].id, "nueva")]
    a, b = (outfits.confirmar(ctx.con, dia.id, decisiones) for _ in range(2))
    assert a.prendas == b.prendas and len(prendas.buscar(ctx.con, estado="borrador")) == 1 and usos(ctx, pantalon) == 1


def test_corregir_un_dia_ya_confirmado(ctx, dia, pantalon):
    outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "mia", pantalon.id)])
    otra = prendas.crear(ctx.con, {"nombre": "Otro"}, "usuario", estado="activa")
    o = outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "mia", otra.id)], fecha=AYER, ocasion="cena", nota="bien")
    assert (o.prendas, o.fecha, o.ocasion, o.nota, usos(ctx, pantalon)) == ([otra.id], AYER, "cena", "bien", 0)


def test_dos_conjuntos_el_mismo_dia_suman_un_uso(ctx, pantalon):
    for clave in "ab":
        o = outfits.recibir_foto(ctx.con, hacer_jpg(), clave, HOY)
        outfits.confirmar(ctx.con, o.id, [Decision(None, "mia", pantalon.id)])
    assert usos(ctx, pantalon) == 1


def test_reprocesar_no_duplica(ctx, dia, pantalon):
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.9, [pantalon.id])]
    outfits.procesar(ctx, dia.id)
    assert len(outfits.obtener(ctx.con, dia.id).detecciones) == 2


def test_corte_a_medias_retoma_sin_repetir_lo_hecho(ctx, pantalon):
    ctx.ia.analisis["dia"] = Analisis([PANTALON, dataclasses.replace(PANTALON, tipo="vaquero")])
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.9, [pantalon.id])]        # la segunda pregunta revienta
    o = outfits.recibir_foto(ctx.con, prenda_sobre_fondo("#4d4636"), "k", HOY)
    vaciar(ctx)
    assert not outfits.obtener(ctx.con, o.id).procesado
    ctx.ia.veredictos = [Veredicto(None, None, 0.2, [pantalon.id])]
    trabajos.reintentar(ctx.con, 1)
    vaciar(ctx)
    d = outfits.obtener(ctx.con, o.id)
    assert d.procesado and [x.propuesta_id for x in d.detecciones] == [pantalon.id, None]
    assert [l[0] for l in ctx.ia.llamadas].count("analizar") == 1


def test_reprocesar_no_toca_un_dia_confirmado(ctx, dia, pantalon):
    antes = outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "mia", pantalon.id)])
    outfits.procesar(ctx, dia.id)
    assert outfits.obtener(ctx.con, dia.id) == antes


def test_nueva_crea_borrador_con_recorte(ctx, dia):
    o = outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "nueva")])
    p = prendas.obtener(ctx.con, o.prendas[0])
    foto = fotos.obtener(ctx.con, p.foto_id)
    assert (p.estado, p.tipo, p.casa, foto.clase, foto.procedencia) == ("borrador", "pantalón", "Madrid", "puesta", "mia")
    assert Image.open(foto.ruta).size == (162, 296) and p.nombre and p.usos == 1


def test_otro_color_no_marca_la_prenda(ctx, pantalon):
    ctx.ia.analisis["dia"] = Analisis([PANTALON])
    ctx.ia.veredictos = [Veredicto(None, pantalon.id, 0.8, [pantalon.id])]
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    d = outfits.obtener(ctx.con, o.id).detecciones[0]
    assert (d.propuesta_id, d.otro_color_de, d.marcada) == (None, pantalon.id, False)


def test_sin_automarcar_no_marca_ninguna(ctx, pantalon):
    ctx.ajustes = dataclasses.replace(ctx.ajustes, automarcar=False)
    ctx.ia.analisis["dia"] = Analisis([PANTALON])
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.99, [pantalon.id])]
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    d = outfits.obtener(ctx.con, o.id).detecciones[0]
    assert (d.marcada, d.candidatas) == (False, [pantalon.id])


def test_una_prenda_no_se_marca_dos_veces(ctx, pantalon):
    ctx.ia.analisis["dia"] = Analisis([PANTALON, PANTALON])
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.9, [pantalon.id])] * 2
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    assert [d.marcada for d in outfits.obtener(ctx.con, o.id).detecciones] == [True, False]


def test_armario_vacio_todo_es_nuevo(ctx):
    ctx.ia.analisis["dia"] = Analisis([PANTALON])
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    d = outfits.obtener(ctx.con, o.id)
    assert d.procesado and d.detecciones[0].candidatas == []


def test_candidatas_sin_foto_se_ofrecen_pero_no_van_a_la_ia(ctx):
    p = prendas.crear(ctx.con, {"nombre": "Sin foto", "tipo": "pantalón", "casa": "Madrid"}, "usuario", estado="activa")
    ctx.ia.analisis["dia"] = Analisis([PANTALON])
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    assert outfits.obtener(ctx.con, o.id).detecciones[0].candidatas == [p.id]
    assert [l[0] for l in ctx.ia.llamadas] == ["analizar"]


def test_cupo_agotado_aplaza_y_permite_a_mano(ctx, pantalon):
    ctx.ia.error = CupoAgotado("Cupo de IA agotado")
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    d = outfits.obtener(ctx.con, o.id)
    assert (d.procesado, d.aviso) == (False, "Cupo de IA agotado")
    assert outfits.confirmar(ctx.con, o.id, [Decision(None, "mia", pantalon.id)]).estado == "puesto"
    ctx.ia.error = None
    vaciar(ctx, datetime(2026, 12, 30, 12))
    assert outfits.obtener(ctx.con, o.id).detecciones == []


@pytest.mark.parametrize("decision", [Decision(None, "mia", 999), Decision(None, "mia", None), Decision(999, "saltar"), Decision(None, "nueva")])
def test_decisiones_imposibles_no_dejan_nada_a_medias(ctx, dia, pantalon, decision):
    with pytest.raises((ValueError, LookupError)):
        outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "mia", pantalon.id), decision])
    assert outfits.obtener(ctx.con, dia.id).estado == "por_confirmar" and usos(ctx, pantalon) == 0


def test_confirmar_sin_prendas_se_rechaza(ctx, dia):
    with pytest.raises(ValueError, match="ninguna"):
        outfits.confirmar(ctx.con, dia.id, [Decision(dia.detecciones[0].id, "saltar")])


def test_registrar_sin_foto(ctx, pantalon):
    o = outfits.registrar(ctx.con, AYER, [pantalon.id], confirmado=False)
    assert o.estado == "por_confirmar" and usos(ctx, pantalon) == 0 and o.prendas == [pantalon.id]
    outfits.registrar(ctx.con, AYER, [pantalon.id], confirmado=True)
    assert usos(ctx, pantalon) == 1


def test_historial_y_borrar(ctx, dia, pantalon):
    assert [o.id for o in outfits.historial(ctx.con, AYER, HOY)] == [dia.id] and outfits.historial(ctx.con, AYER, AYER) == []
    outfits.borrar(ctx.con, dia.id)
    assert outfits.historial(ctx.con, AYER, HOY) == []
    vaciar(ctx)


def test_bajo_un_jersey_pregunta_por_la_camiseta(ctx):
    jersey = Vista(tipo="jersey", papel="arriba", tono="gris medio", caja=(20, 20, 80, 60))
    ctx.ia.analisis["dia"] = Analisis([jersey, PANTALON])
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    ultima = outfits.obtener(ctx.con, o.id).detecciones[-1].vista
    assert (ultima["tipo"], ultima["visibilidad"]) == ("camiseta", "tapada")


def test_si_se_ve_la_camisa_no_pregunta(ctx):
    ctx.ia.analisis["dia"] = Analisis([Vista(tipo="jersey", papel="arriba", tono="gris medio", caja=(20, 20, 80, 60)),
                                      Vista(tipo="camisa", papel="arriba", tono="azul", visibilidad="parcial", caja=(40, 18, 60, 24))])
    o = outfits.recibir_foto(ctx.con, hacer_jpg(), "k", HOY)
    vaciar(ctx)
    assert len(outfits.obtener(ctx.con, o.id).detecciones) == 2


def test_borrar_un_dia_borra_su_foto_del_disco(ctx, dia):
    foto = fotos.obtener(ctx.con, dia.foto_id)
    fotos.miniatura(foto, 320)
    outfits.borrar(ctx.con, dia.id)
    assert not foto.ruta.exists() and not list((foto.ruta.parent.parent / "derivadas").glob(foto.ruta.stem + "*"))


def test_una_prenda_se_propone_solo_donde_mas_encaja(ctx, pantalon):
    """Visto con una foto real: el jersey se proponía también para la camisa de debajo."""
    ctx.ia.analisis["dia"] = Analisis([PANTALON, PANTALON])
    ctx.ia.veredictos = [Veredicto(pantalon.id, None, 0.7, [pantalon.id]), Veredicto(pantalon.id, None, 0.95, [pantalon.id])]
    o = outfits.recibir_foto(ctx.con, prenda_sobre_fondo("#4d4636"), "k", HOY)
    vaciar(ctx)
    una, otra = outfits.obtener(ctx.con, o.id).detecciones
    assert (una.propuesta_id, una.marcada, una.candidatas) == (None, False, [])
    assert (otra.propuesta_id, otra.marcada, otra.candidatas) == (pantalon.id, True, [pantalon.id])


def test_repetir_la_foto_de_un_dia_borrado_no_reutiliza_numeros(ctx, jpg):
    """El móvil guarda cada foto por su número y un reconocimiento a medias escribe en el suyo."""
    a = outfits.recibir_foto(ctx.con, jpg, "k", HOY)
    outfits.borrar(ctx.con, a.id)
    b = outfits.recibir_foto(ctx.con, jpg, "k2", HOY)
    assert b.id > a.id and b.foto_id > a.foto_id
