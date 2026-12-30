from app.emparejar import candidatas
from app.ia.base import Vista
from app.prendas import crear

VISTA = Vista(tipo="camiseta", papel="arriba", tono="negro")


def camiseta(con, hexa, casa="Madrid", estado="activa", **k):
    return crear(con, {"nombre": hexa, "tipo": "camiseta", "tono_hex": hexa, "casa": casa, **k}, "usuario", estado=estado).id


def test_mismo_papel_casa_actual_y_tono(con):
    lejos = camiseta(con, "#f8f9fa")
    cerca = camiseta(con, "#1e1e20")
    otra_casa = camiseta(con, "#1e1e20", casa="Pueblo")
    borrador = camiseta(con, "#404347", estado="borrador")
    camiseta(con, "#1e1e20", estado="archivada")
    camiseta(con, "#1e1e20", estado="deseada")
    crear(con, {"nombre": "pantalón", "tipo": "pantalón", "tono_hex": "#1e1e20"}, "usuario", estado="activa")
    assert [p.id for p in candidatas(con, VISTA, "#202022", "Madrid")] == [cerca, borrador, otra_casa, lejos]


def test_ocho_como_maximo_y_las_mas_usadas_primero(con):
    ids = [camiseta(con, "#1e1e20") for _ in range(10)]
    con.execute("UPDATE prendas SET usos_previos = 50 WHERE id = ?", (ids[3],))
    r = [p.id for p in candidatas(con, VISTA, "#202022", "Madrid")]
    assert len(r) == 8 and r[0] == ids[3]


def test_sudadera_y_cardigan_se_miran_juntos(con):
    """Lo que la IA llama «arriba» yo puedo tenerlo como «capa», y al revés."""
    c = crear(con, {"nombre": "cárdigan", "tipo": "cárdigan", "tono_hex": "#1e1e20"}, "usuario", estado="activa")
    a = camiseta(con, "#f8f9fa")
    assert [p.id for p in candidatas(con, VISTA, "#202022", "Madrid")] == [c.id, a]


def test_prenda_sin_tono_sale_antes_que_las_de_color_muy_distinto(con):
    sin = crear(con, {"nombre": "x", "tipo": "camiseta", "casa": "Madrid"}, "usuario", estado="activa").id
    con_tono = camiseta(con, "#f8f9fa")
    assert [p.id for p in candidatas(con, VISTA, "#202022", "Madrid")] == [sin, con_tono]


def test_sin_tono_medido_usa_el_nombre(con):
    blanca, negra = camiseta(con, "#f8f9fa"), camiseta(con, "#1e1e20")
    assert [p.id for p in candidatas(con, VISTA, None, "Madrid")] == [negra, blanca]


def test_para_lo_tapado_primero_las_del_mismo_tipo_mas_usadas(con):
    jersey = crear(con, {"nombre": "j", "tipo": "jersey", "casa": "Madrid"}, "usuario", estado="activa").id
    poca, mucha = camiseta(con, "#1e1e20"), camiseta(con, "#f8f9fa")
    con.execute("UPDATE prendas SET usos_previos = 9 WHERE id IN (?, ?)", (mucha, jersey))
    tapada = Vista(tipo="camiseta", papel="arriba", tono="", visibilidad="tapada")
    assert [p.id for p in candidatas(con, tapada, None, "Madrid")] == [mucha, poca, jersey]


def test_en_una_foto_oscura_la_del_mismo_tipo_no_se_queda_fuera(con):
    # Foto real en el espejo: una gabardina verde claro medida casi negra, con muchos jerséis oscuros en el armario
    for i in range(10):
        crear(con, {"nombre": f"j{i}", "tipo": "jersey", "tono_hex": "#4a4745", "casa": "Madrid"}, "usuario", estado="activa")
    mia = crear(con, {"nombre": "g", "tipo": "gabardina", "tono_hex": "#9a9c86", "casa": "Madrid"}, "usuario", estado="activa")
    vista = Vista(tipo="gabardina", papel="capa", tono="caqui oscuro")
    assert candidatas(con, vista, "#4a4740", "Madrid")[0].id == mia.id
