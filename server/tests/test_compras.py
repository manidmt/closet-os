"""Un armario como el de verdad: mucho de arriba y poco de abajo y de calzado."""
from datetime import date, datetime

import pytest

from app import altas, compras, estilos, outfits, prendas, sugerencias
from app.ia.base import Analisis, Propuesta, Vista
from app.tiendas.pagina import PaginaCruda
from app.vocabulario import TONOS

from .conftest import hacer_jpg, vaciar

HOY = date(2026, 12, 30)
AHORA = datetime(2026, 12, 30, 10)
TODO = ["primavera", "verano", "otoño", "invierno"]
FRIO = ["primavera", "otoño", "invierno"]


@pytest.fixture
def alta(con):
    def crear(nombre, tipo, tono=None, estado="activa", **k):
        return prendas.crear(con, {"nombre": nombre, "tipo": tipo, **({"tono": tono, "tono_hex": TONOS[tono]} if tono else {}), "casa": "Madrid", **k}, "usuario", estado=estado).id
    return crear


@pytest.fixture
def armario(con, alta):
    ids = {
        **{f"jersey {t}": alta(f"Jersey {t}", "jersey", t, formalidad=3, corte="regular", tejido="lana", temporadas=FRIO) for t in ("azul marino", "crudo", "burdeos", "camel", "verde botella", "gris jaspeado")},
        **{f"camiseta {t}": alta(f"Camiseta {t}", "camiseta", t, formalidad=2, corte="boxy", temporadas=TODO) for t in ("blanco óptico", "azul celeste", "negro lavado", "gris claro", "rosa palo", "verde salvia")},
        "negro": alta("Pantalón Nicco", "pantalón", "negro", formalidad=3, corte="regular", temporadas=FRIO),
        "vaquero": alta("Jeans", "vaquero", "vaquero oscuro", corte="ancho"),
        "botas": alta("Botas de ante", "botas", "topo", formalidad=3, temporadas=FRIO),
        "blancas": alta("Stan Smith", "zapatillas", "blanco óptico", formalidad=2, temporadas=TODO),
        "correr": alta("Puma Velocity", "zapatillas", "turquesa", formalidad=1, temporadas=TODO),
        "plumifero": alta("Plumífero", "plumífero", "piedra", formalidad=2, grosor="grueso", temporadas=["invierno"]),
        "abrigo": alta("Abrigo gris", "abrigo", "gris marengo", formalidad=4, grosor="grueso", temporadas=["otoño", "invierno"]),
        "gabardina": alta("Gabardina", "gabardina", "beige", formalidad=4, temporadas=["primavera", "otoño"]),
        "cazadora": alta("Cazadora", "cazadora", "azul marino", formalidad=2, temporadas=["primavera", "otoño"]),
    }
    con.execute("DELETE FROM trabajos")
    return ids


def ver(con, pid):
    return compras.veredicto(con, pid, HOY)


# --- La medida --------------------------------------------------------------------

def test_lo_que_falta_es_calzado_y_pantalones_nunca_otra_de_arriba(con, armario):
    q = compras.que_falta(con, HOY)
    assert 3 <= len(q.huecos) <= 5
    assert {h.prenda.papel for h in q.huecos[:3]} == {"abajo", "calzado"}
    assert not any("negr" in h.prenda.nombre or "blanc" in h.prenda.nombre for h in q.huecos if h.prenda.tipo not in ("botas", "zapatos"))  # ya las tiene de ese color
    papeles = [h.prenda.papel for h in q.huecos]
    assert "arriba" not in papeles and max(map(papeles.count, papeles)) <= 2
    assert [(s.papel, s.tienes) for s in q.servido] == [("arriba", 12)]


def test_cada_hueco_trae_su_motivo_y_ejemplos_con_su_ropa(con, armario):
    h = next(h for h in compras.huecos(con, HOY) if h.prenda.papel == "calzado")
    assert "3 pares de calzado para 12 partes de arriba" in h.zona and "«Puma Velocity» solo vale para ir deportivo" in h.zona
    assert h.porque and h.cada <= 7 and h.prenda.id < 0
    assert len(h.ejemplos) == 3 and all(h.prenda.id in e and set(e) - {h.prenda.id} <= set(armario.values()) for e in h.ejemplos)


def test_un_pantalon_mas_sale_mas_que_una_camiseta_mas_aunque_abra_menos_que_el_calzado(con, armario, alta):
    chino, camisa = ver(con, alta("Chino", "chino", "verde oliva", "deseada", formalidad=3, temporadas=FRIO)), ver(con, alta("Camisa", "camisa", "blanco roto", "deseada", formalidad=3))
    assert chino.valor == "si" and chino.cada <= 7
    assert camisa.cada > chino.cada and camisa.valor == "depende" and "no tienes camisas" in camisa.frase
    assert "El número engaña" in " ".join(chino.motivos) and f"Abre {chino.abre} outfits" in chino.motivos[0]


def test_casi_igual_a_dos_que_ya_tiene_es_un_no_y_dice_cuales(con, armario, alta):
    alta("Jersey de ochos", "jersey", "gris jaspeado", formalidad=3, corte="recto", estampado="Ochos y trenzas verticales en relieve", temporadas=FRIO)
    v = ver(con, alta("Jersey gris", "jersey", "gris medio", "deseada", formalidad=3, corte="regular", tejido="lana", estampado="liso", temporadas=FRIO))
    assert v.valor == "no" and v.titulo == "No te hace falta"
    assert v.frase.startswith("Ya tienes dos casi iguales: ") and "Jersey de ochos" in v.frase and "Jersey gris jaspeado" in v.frase


def test_tambien_vale_un_no_en_lo_que_escasea(con, armario, alta):
    v = ver(con, alta("Pantalón negro", "pantalón", "negro", "deseada", formalidad=3, corte="recto", temporadas=FRIO))
    assert v.valor == "no" and "Pantalón Nicco" in v.frase


def test_mira_en_todas_las_casas_y_dice_en_cual_esta(con, armario, alta):
    prendas.actualizar(con, armario["negro"], {"casa": "Pueblo"}, "usuario")
    assert "«Pantalón Nicco» (en «Pueblo»)" in ver(con, alta("Pantalón negro", "pantalón", "negro", "deseada")).frase


def test_mismo_color_con_otro_corte_o_con_dibujo_se_parece_pero_no_es_igual(con, armario, alta):
    v = ver(con, alta("Vaquero recto", "vaquero", "vaquero oscuro", "deseada", corte="recto"))
    assert v.valor == "si" and "mira antes «Jeans»" in v.frase
    assert [(x.id, x.casi_igual, x.diferencias) for x in v.parecidas][0] == (armario["vaquero"], False, ["corte ancho"])


def test_marino_y_negro_no_se_dan_por_parecidos(con, armario, alta):
    v = ver(con, alta("Chino marino", "pantalón", "azul marino", "deseada"))
    assert armario["negro"] not in [x.id for x in v.parecidas]


def test_lo_que_no_pega_con_casi_nada_es_un_no_con_motivo(con, armario, alta):
    alta("Camiseta de rayas", "camiseta", "crudo", formalidad=2), alta("Camiseta marrón", "camiseta", "marrón", formalidad=2)
    v = ver(con, alta("Zapatos de charol", "zapatos", "negro", "deseada", formalidad=5))
    assert v.valor == "no" and v.titulo == "Le sacarías poco partido" and v.frase == "Solo pega con 6 de tus 14 partes de arriba."
    assert "es muy de deporte para" in next(x.motivo for x in v.no_pega if x.id == armario["camiseta azul celeste"])


def test_marino_sobre_marino_chirria_pero_no_con_un_vaquero_ni_de_negro_entero(con, armario, alta):
    marino = alta("Camiseta marino", "camiseta", "azul marino", formalidad=2)
    assert [x.motivo for x in ver(con, alta("Chino marino", "chino", "azul marino", "deseada", formalidad=3)).no_pega if x.id == marino] == ["Arriba y abajo quedarían casi del mismo color"]
    assert marino not in [x.id for x in ver(con, alta("Vaquero", "vaquero", "vaquero oscuro", "deseada")).no_pega]
    negra = alta("Camiseta negra", "camiseta", "negro", formalidad=2)
    assert negra not in [x.id for x in ver(con, alta("Otro negro", "pantalón", "negro", "deseada", formalidad=3)).no_pega]


def test_lo_de_verano_se_compara_con_lo_de_verano(con, armario, alta):
    v = ver(con, alta("Bermudas", "pantalón corto", "arena", "deseada", formalidad=2, temporadas=["verano"]))
    assert v.pega[0].total == 6 and "en verano" in v.frase and "Solo pega" not in v.frase
    assert any("Si te falta por añadir la de verano" in m for m in v.motivos)
    assert all(armario["botas"] not in e for e in v.ejemplos)


def test_otro_abrigo_del_mismo_tipo_no_es_una_necesidad(con, armario, alta):
    v = ver(con, alta("Plumífero negro", "plumífero", "negro", "deseada", temporadas=["invierno"], formalidad=2))
    assert v.valor == "depende" and "«Plumífero», que hace el mismo papel" in v.frase


def test_no_pone_un_cardigan_encima_de_una_sudadera(con, armario, alta):
    sudadera = alta("Sudadera", "sudadera", "azul marino", formalidad=2)
    v = ver(con, alta("Cárdigan", "cárdigan", "crudo", "deseada", formalidad=3))
    assert sudadera in [x.id for x in v.no_pega] and not any(sudadera in e for e in v.ejemplos)


def test_rescata_lo_que_no_tiene_con_que_ponerse(con, armario, alta):
    traje = alta("Pantalón de traje", "pantalón", "gris marengo", formalidad=5, temporadas=FRIO)  # solo con las botas, y a medias
    v = ver(con, alta("Zapatos", "zapatos", "negro", "deseada", formalidad=4))
    assert v.rescata == [traje] and any("Daría salida a «Pantalón de traje»" in m for m in v.motivos)


def test_lo_olvidado_solo_cuenta_cuando_hay_dias_apuntados_de_sobra(con, armario, alta):
    chino = alta("Chino", "chino", "verde oliva", "deseada", formalidad=3, temporadas=FRIO)
    ponerse = [armario["jersey crudo"], armario["negro"], armario["botas"]]
    outfits.registrar(con, date(2026, 12, 1), ponerse, True)
    assert ver(con, chino).rescata == []
    for d in range(2, 26):
        outfits.registrar(con, date(2026, 12, d), ponerse, True)
    rescata = ver(con, chino).rescata
    assert rescata and armario["jersey crudo"] not in rescata


# --- Datos que faltan --------------------------------------------------------------

def test_sin_saber_que_es_dice_lo_que_ya_se_puede_decir(con, armario):
    v = ver(con, prendas.crear(con, {"referencia": "1234/567"}, "tienda", "deseada").id)
    assert v.valor == "pendiente" and "tipo" in v.faltan
    de = {s.papel: s for s in v.si_fuera}
    assert de["abajo"].valor == de["calzado"].valor == "si" and de["arriba"].valor == "no" and de["arriba"].cada > de["abajo"].cada


@pytest.mark.parametrize("datos,tipo", [
    ({"nombre": "Jeans baggy"}, "vaquero"), ({"nombre": "Pantalón corto de lino"}, "pantalón corto"), ({"enlace": "https://shop.mango.com/es/es/p/hombre/jerseis/jersey-punto-lana_87070616"}, "jersey"),
    ({"nombre": "Producto 33", "enlace": "https://camisa.example.com/x"}, None)])
def test_mientras_mira_la_foto_adivina_por_el_nombre_o_el_enlace(con, datos, tipo):
    assert compras.adivinar_tipo(prendas.crear(con, datos, "tienda", "deseada")) == tipo


def test_si_el_tipo_es_una_suposicion_lo_dice(con, armario):
    p = prendas.crear(con, {"nombre": "Chino de algodón", "tono": "verde oliva"}, "tienda", "deseada")
    assert ver(con, p.id).motivos[0] == "Aún no he visto la foto: por el nombre creo que es de tipo «chino»."
    prendas.actualizar(con, p.id, {"tipo": "chino"}, "usuario")
    assert not any("creo que es" in m for m in ver(con, p.id).motivos)


def test_sin_color_avanza_por_el_tipo_y_avisa(con, armario, alta):
    v = ver(con, alta("Chino", "pantalón", None, "deseada"))
    assert v.valor == "si" and v.titulo == "En principio, sí" and v.faltan == ["tono"]
    assert any("No sé el color" in m for m in v.motivos) and [x.id for x in v.parecidas] == [armario["negro"]] and not v.parecidas[0].casi_igual


def test_con_el_armario_vacio_lo_dice(con, alta):
    v = ver(con, alta("Chino", "chino", "azul marino", "deseada"))
    assert v.valor == "pendiente" and "arriba y calzado" in v.frase
    q = compras.que_falta(con, HOY)
    assert q.huecos == [] and q.servido == []


def test_con_el_armario_a_medias_cuenta_con_lo_que_hay(con, alta):
    alta("Camiseta", "camiseta", "blanco óptico"), alta("Vaquero", "vaquero", "vaquero oscuro")
    q = compras.que_falta(con, HOY)
    assert q.huecos[0].prenda.papel == "calzado" and q.huecos[0].zona == "No tienes calzado."
    v = ver(con, alta("Chino", "chino", "caqui", "deseada"))
    assert v.valor == "si" and any("Todavía no hay pares de calzado" in m for m in v.motivos) and v.ejemplos == []


def test_un_accesorio_no_se_juzga_por_outfits(con, armario, alta):
    v = ver(con, alta("Cinturón", "cinturón", "marrón", "deseada"))
    assert v.valor == "depende" and "No tienes cinturones" in v.frase


# --- Una deseada no es del armario ----------------------------------------------------

@pytest.fixture
def deseada(armario, alta):
    return alta("Chino oliva", "chino", "verde oliva", "deseada", formalidad=3, temporadas=FRIO)


def test_no_sale_en_sugerencias_ni_en_la_ruleta(con, armario, deseada):
    con.execute("INSERT INTO sugerencias (clave, valor) VALUES (?, 'gusta')", (sugerencias.clave_de([armario["jersey crudo"], deseada, armario["botas"]]),))
    assert deseada not in sugerencias.disponibles(con) and sugerencias.listar(con, HOY) == []
    vistos = []
    while (o := sugerencias.otro(con, [], vistos, HOY)):
        assert deseada not in o.prendas
        vistos.append(o.prendas)
        if len(vistos) > 60:
            break
    assert len(vistos) > 10


def test_si_se_abre_a_proposito_la_ruleta_la_respeta(con, armario, deseada):
    assert deseada in sugerencias.otro(con, [deseada], [], HOY).prendas


def test_no_se_puede_apuntar_como_puesta_ni_cuenta_usos(con, armario, deseada):
    with pytest.raises(ValueError, match="Todavía no tienes «Chino oliva»"):
        outfits.registrar(con, HOY, [armario["jersey crudo"], deseada, armario["botas"]], True)
    assert outfits.historial(con, HOY, HOY) == [] and prendas.obtener(con, deseada).usos == 0


def test_no_llega_a_la_ia_al_pensar_outfits(ctx, armario, deseada):
    con, suyo = ctx.con, [armario["jersey crudo"], deseada, armario["botas"]]
    sugerencias.valorar(con, suyo, "gusta")
    ctx.ia.propuestas = [Propuesta(suyo, "Con lo que no tiene", "", "diario"), Propuesta([armario["jersey crudo"], armario["negro"], armario["botas"]], "Bueno", "", "diario")]
    sugerencias.programar(con, AHORA)
    vaciar(ctx, AHORA)
    assert ctx.ia.llamadas == [("combinar", len(sugerencias.disponibles(con)), [], [])]
    assert [s.titulo for s in sugerencias.listar(con, HOY)] == ["Bueno"]
    with pytest.raises(ValueError, match="todavía no tiene"):
        sugerencias.proponer(con, suyo, "x", "y")


def test_ni_en_los_huecos_ni_entre_lo_que_ya_tiene(con, armario, deseada, alta):
    v = ver(con, alta("Chino verde", "chino", "verde oliva", "deseada", formalidad=3, temporadas=FRIO))
    assert v.valor == "si" and v.parecidas == []
    assert next(h for h in compras.huecos(con, HOY) if h.prenda.nombre == "Chino verde oliva").deseadas == [v_id for v_id in (deseada + 1, deseada)]


def test_no_esta_en_ninguna_casa_hasta_que_se_compra(ctx, armario):
    con = ctx.con
    p = compras.desear_alta(ctx, altas.desde_texto(ctx, "4860/106/505")).prenda
    assert (p.estado, p.casa) == ("deseada", None) and "casa" not in p.origenes
    prendas.fijar_casa_actual(con, "Pueblo")
    c = compras.comprada(ctx, p.id, HOY)
    assert (c.estado, c.casa, c.fecha_compra) == ("activa", "Pueblo", "2026-12-30")
    assert con.execute("SELECT 1 FROM trabajos WHERE tipo = 'sugerir_outfits'").fetchone()
    with pytest.raises(ValueError):
        compras.desear(ctx, p.id)


def test_guardarla_desde_la_ficha_tambien_le_pone_casa(con, armario, deseada):
    con.execute("UPDATE prendas SET casa = NULL WHERE id = ?", (deseada,))
    assert prendas.cambiar_estado(con, deseada, "activa").casa == "Madrid"


def test_descartar_la_archiva_y_no_vale_para_la_ropa_suya(ctx, armario, deseada):
    assert compras.descartar(ctx, deseada).estado == "archivada"
    with pytest.raises(ValueError):
        compras.descartar(ctx, armario["negro"])


def test_se_completa_como_cualquier_alta_y_con_una_sola_mirada_de_la_ia(ctx, armario, monkeypatch):
    monkeypatch.setattr(altas.red, "descargar_imagen", lambda url: hacer_jpg(color="#5c6138" if url.endswith("1.jpg") else "#5c6139"))
    ctx.ia.analisis["prenda"] = Analisis([Vista(tipo="chino", papel="abajo", tono="verde oliva", formalidad=3)])
    cruda = PaginaCruda("https://tienda.example.com/chino", ['{"@type": "Product", "name": "Chino recto", "image": ["https://tienda.example.com/1.jpg", "https://tienda.example.com/2.jpg"]}'], {}, "", [])
    r = compras.desear_alta(ctx, altas.desde_pagina(ctx, cruda))
    assert r.siguiente == "esperar" and ver(ctx.con, r.prenda.id).valor == "si"  # ya por el nombre
    vaciar(ctx, AHORA)
    p = prendas.obtener(ctx.con, r.prenda.id)
    assert (p.estado, p.tipo) == ("deseada", "chino") and p.foto_id and ver(ctx.con, p.id).faltan == []
    assert [x[0] for x in ctx.ia.llamadas] == ["analizar"]
    compras.comprada(ctx, p.id, HOY)
    assert ctx.con.execute("SELECT COUNT(*) FROM trabajos WHERE tipo = 'medir_foto' AND estado = 'pendiente'").fetchone()[0] == 1


# --- Estilos -----------------------------------------------------------------------------

def test_mi_estilo_dice_que_tiene_por_que_y_que_falta(con, armario):
    e = compras.mi_estilo(con, "Old money", HOY)
    de = {x.id: x for x in e.tienes}
    assert de[armario["jersey crudo"]].nivel == "encaja" and "lana" in de[armario["jersey crudo"]].a_favor
    assert de[armario["correr"]].nivel == "no" and "turquesa" in de[armario["correr"]].en_contra
    faltan = [h.prenda.tipo for h in e.falta]
    assert "jersey" not in faltan and {"camisa", "americana", "mocasines"} <= set(faltan)
    assert "Es por estilo, no por necesidad" in next(h for h in e.falta if h.prenda.tipo == "camisa").porque


def test_lo_que_falta_sale_de_la_pauta_que_escriba(con, armario):
    estilos.guardar(con, "Old money", "", {"tipo": ["chaleco", "cinturón", "botas"], "tono": ["burdeos"]}, {})
    falta = {h.prenda.tipo: h for h in compras.mi_estilo(con, "Old money", HOY).falta}
    assert falta["chaleco"].prenda.nombre == "Chaleco burdeos" and falta["cinturón"].cada is None
    assert "Las que tienes no encajan: «Botas de ante»" in falta["botas"].porque


def test_el_veredicto_tambien_mira_el_estilo(con, armario, deseada):
    e = ver(con, deseada).estilo[0]
    assert (e.pauta, e.nivel) == ("Old money", "encaja") and "chino" in e.a_favor
