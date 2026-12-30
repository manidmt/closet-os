import json
import os
import stat
import subprocess
import time

import pytest

from app.ia.base import CupoAgotado, FalloIA, Vista
from app.ia.codex import Codex
from app.tiendas.ficha import Referencia, fotos_inditex

VISTA = {"tipo": "pantalón", "tono": "caqui oscuro", "corte": "balloon", "largo": "normal", "tejido": "algodón", "grosor": "medio", "estampado": None,
         "logo": "ninguno", "formalidad": 2, "temporadas": ["otoño"], "visibilidad": "visible", "caja": [30, 40, 70, 95]}
ANALISIS = {"prendas": [VISTA], "marca": None, "referencia": None, "codigo_color": None, "talla": None, "composicion": None, "nombre": None}
VEREDICTO = {"prenda_id": 1, "otro_color_de": None, "confianza": 0.9, "orden": [1, 2]}
ZARA = "https://static.zara.net/assets/public/aa/bb"
FICHA = {"encontrada": True, "nombre": "PANTALÓN BALLOON FIT ESTRUCTURA", "url_producto": "https://www.zara.com/ad/es/pantalon-balloon-fit-estructura-p04860106.html",
         "composicion": "98% algodón, 2% elastano", "precio": 29.95, "descripcion": None, "imagenes": [
             f"{ZARA}/04514106505-p/04514106505-p.jpg?w=560", f"{ZARA}/04514106800-e1/04514106800-e1.jpg", f"{ZARA}/04514106505-e1/04514106505-e1.jpg?w=560",
             f"{ZARA}/iconos_mendue-7.svg", "https://otra.com/04514106505-e1.jpg"]}


@pytest.fixture
def codex_falso(tmp_path, monkeypatch):
    """Ejecutable que guarda sus argumentos, lee stdin hasta el final y escribe la respuesta preparada."""
    exe = tmp_path / "codex"
    exe.write_text(f"""#!/usr/bin/env python3
import json, sys, time
from pathlib import Path
base = Path({str(tmp_path)!r})
sys.stdin.read()
(base / "args.json").write_text(json.dumps(sys.argv[1:]))
guion = json.loads((base / "guion.json").read_text())
time.sleep(guion.get("espera", 0))
sys.stderr.write(guion.get("error", ""))
if guion.get("respuesta") is not None and "-o" in sys.argv:
    Path(sys.argv[sys.argv.index("-o") + 1]).write_text(guion["respuesta"])
sys.exit(guion.get("codigo", 0))
""")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    foto = tmp_path / "foto.jpg"
    foto.write_bytes(b"x")

    class Falso:
        ia = Codex(ejecutable=str(exe))
        ruta = foto

        def responde(self, respuesta=None, **resto):
            texto = respuesta if isinstance(respuesta, str) or respuesta is None else json.dumps(respuesta)
            (tmp_path / "guion.json").write_text(json.dumps({"respuesta": texto, **resto}))

        def args(self):
            return json.loads((tmp_path / "args.json").read_text())

    return Falso()


def test_analiza_y_deduce_el_papel(codex_falso):
    codex_falso.responde(ANALISIS)
    a = codex_falso.ia.analizar(codex_falso.ruta, "dia")
    assert (a.vistas[0].papel, a.vistas[0].corte, a.vistas[0].caja) == ("abajo", "balloon", (30, 40, 70, 95))
    args = codex_falso.args()
    assert args[args.index("-s") + 1] == "read-only" and str(codex_falso.ruta) in args


def test_no_deja_stdin_abierto(codex_falso):
    codex_falso.responde(ANALISIS)
    lee, escribe = os.pipe()
    guardado = os.dup(0)
    os.dup2(lee, 0)             # un stdin que nunca se cierra, como el del servicio
    try:
        codex_falso.ia.limite = 2
        codex_falso.ia.analizar(codex_falso.ruta, "dia")
    finally:
        os.dup2(guardado, 0)
        for fd in (lee, escribe, guardado):
            os.close(fd)


@pytest.mark.parametrize("respuesta", ["no es json", {"prendas": []}, {**ANALISIS, "prendas": [{**VISTA, "corte": "skinny"}]}, {**ANALISIS, "prendas": [{**VISTA, "caja": [1, 2]}]}, None])
def test_respuesta_fuera_de_esquema_es_fallo(codex_falso, respuesta):
    codex_falso.responde(respuesta)
    with pytest.raises(FalloIA):
        codex_falso.ia.analizar(codex_falso.ruta, "dia")


def _emparejar(f):
    vista = Vista(**{**VISTA, "papel": "abajo"})
    return f.ia.emparejar(f.ruta, vista, [(1, f.ruta), (2, f.ruta)])


@pytest.mark.parametrize("cambio", [{"prenda_id": 99}, {"otro_color_de": 99}, {"orden": [1, 99]}])
def test_prenda_no_ofrecida_es_fallo(codex_falso, cambio):
    codex_falso.responde({**VEREDICTO, **cambio})
    with pytest.raises(FalloIA, match="99"):
        _emparejar(codex_falso)


def test_ninguna_es_respuesta_valida(codex_falso):
    codex_falso.responde({**VEREDICTO, "prenda_id": None, "otro_color_de": 2})
    v = _emparejar(codex_falso)
    assert v.prenda_id is None and v.otro_color_de == 2
    assert "ninguna" in codex_falso.args()[-1].lower()


@pytest.mark.parametrize("error", ["ERROR: You've hit your usage limit. Try again later.", "429 Rate limit reached"])
def test_cupo_agotado_se_distingue(codex_falso, error):
    codex_falso.responde(None, error=error, codigo=1)
    with pytest.raises(CupoAgotado):
        codex_falso.ia.analizar(codex_falso.ruta, "dia")


def test_ficha_solo_fotos_oficiales_y_del_color(codex_falso):
    codex_falso.responde(FICHA)
    f = codex_falso.ia.buscar_ficha(Referencia("Zara", "4860/106", "505"))
    assert f.fotos == [(f"{ZARA}/04514106505-e1/04514106505-e1.jpg?w=560", "plano"), (f"{ZARA}/04514106505-p/04514106505-p.jpg?w=560", "puesta")]
    assert (f.nombre, f.precio, f.codigo_color) == ("Pantalón balloon fit estructura", 29.95, "505")
    assert 'web_search="live"' in codex_falso.args()


def test_ficha_sin_color_se_queda_con_uno(codex_falso):
    codex_falso.responde(FICHA)
    f = codex_falso.ia.buscar_ficha(Referencia("Zara", "4860/106", None))
    assert f.codigo_color == "505" and len(f.fotos) == 2


@pytest.mark.parametrize("cambio", [
    {"encontrada": False}, {"url_producto": "https://www.zara.com/es/es/otro-p05555106.html"},
    {"url_producto": "https://imitacion.com/pantalon-p04860106.html"}, {"url_producto": None}])
def test_ficha_de_otra_referencia_se_descarta(codex_falso, cambio):
    codex_falso.responde({**FICHA, **cambio})
    assert codex_falso.ia.buscar_ficha(Referencia("Zara", "4860/106", "505")) is None


def test_ficha_de_mango_exige_la_referencia(codex_falso):
    codex_falso.responde({**FICHA, "url_producto": "https://shop.mango.com/es/es/p/hombre/pantalon/47021359", "imagenes": []})
    assert codex_falso.ia.buscar_ficha(Referencia("Mango", "47021359", "32")).nombre
    assert codex_falso.ia.buscar_ficha(Referencia("Mango", "87070616", "56")) is None


def test_ficha_de_massimo_dutti(codex_falso):
    base = "https://static.massimodutti.net/assets/public/a"
    fotos = [f"{base}/03701525211-o6/03701525211-o6.jpg?f=auto&w=4000", f"{base}/03701525211-r/03701525211-r.jpg?w=200", f"{base}/03701525211-o1/03701525211-o1.jpg?f=auto&w=4000"]
    codex_falso.responde({**FICHA, "url_producto": "https://www.massimodutti.com/ww/es/pantalon-l03701525?pelement=1", "imagenes": fotos})
    f = codex_falso.ia.buscar_ficha(Referencia("Massimo Dutti", "3701/525"), "pantalón pinzas, gris topo")
    assert (f.marca, f.codigo_color) == ("Massimo Dutti", "211")
    assert f.fotos == [(f"{base}/03701525211-o1/03701525211-o1.jpg?f=auto&w=1500", "puesta"), (f"{base}/03701525211-o6/03701525211-o6.jpg?f=auto&w=1500", "puesta")]
    assert "gris topo" in " ".join(codex_falso.args())
    assert codex_falso.ia.buscar_ficha(Referencia("Pull&Bear", "3701/525")) is None


def test_fotos_del_correo_de_pull_and_bear_tambien_valen():
    u = "https://static.pullandbear.net/assets/public/a/07232542401-C/07232542401-C.jpg?ts=1"
    assert fotos_inditex("Pull&Bear", [u], None) == ("401", [(u, "puesta")])


def test_ficha_de_el_corte_ingles_se_valida_por_las_fotos(codex_falso):
    dam = "https://dam.elcorteingles.es/producto/www-001004913601276"
    codex_falso.responde({**FICHA, "url_producto": "https://www.elcorteingles.es/moda-hombre/A58189605-jersey/", "imagenes": [f"{dam}-01.jpg", f"{dam}-s0.jpg", f"{dam}-00.jpg"]})
    f = codex_falso.ia.buscar_ficha(Referencia("El Corte Inglés", "001004913601276"))
    assert f.fotos == [(f"{dam}-s0.jpg", "plano"), (f"{dam}-00.jpg", "puesta"), (f"{dam}-01.jpg", "puesta")] and f.codigo_color is None
    assert codex_falso.ia.buscar_ficha(Referencia("El Corte Inglés", "001004913601151")) is None


def test_tiempo_agotado_mata_el_proceso(codex_falso):
    codex_falso.responde(ANALISIS, espera=30)
    codex_falso.ia.limite = 0.5
    t = time.time()
    with pytest.raises(FalloIA, match="tardó"):
        codex_falso.ia.analizar(codex_falso.ruta, "dia")
    assert time.time() - t < 5
    assert subprocess.run(["pgrep", "-f", codex_falso.ia.ejecutable], capture_output=True).returncode == 1


def test_el_plano_usa_todas_las_fotos(codex_falso, tmp_path):
    codex_falso.responde(None)
    with pytest.raises(FalloIA):
        codex_falso.ia.generar_plano([codex_falso.ruta, codex_falso.ruta], "gabardina", tmp_path / "s.png")
    args = codex_falso.args()
    assert args.count("-i") == 2 and "2 fotos" in args[-1] and "misma prenda" in args[-1]


def test_plano_sin_imagen_es_fallo(codex_falso, tmp_path):
    codex_falso.responde(None)
    with pytest.raises(FalloIA):
        codex_falso.ia.generar_plano([codex_falso.ruta], "pantalón", tmp_path / "s.png")


def test_combinar_manda_el_armario_y_los_gustos(codex_falso):
    codex_falso.responde({"outfits": [{"prendas": [3, 1, 2], "titulo": "Domingo", "motivo": "Va", "ocasion": "diario"}]})
    r = codex_falso.ia.combinar(["- 1 [abajo]: vaquero"], codex_falso.ruta, [[7, 8]], [[1, 2]])
    assert (r[0].prendas, r[0].titulo) == ([3, 1, 2], "Domingo")


def test_un_look_admite_ropa_que_yo_no_llevaria_y_cuenta_personas(codex_falso):
    codex_falso.responde({**ANALISIS, "prendas": [{**VISTA, "tipo": "falda"}], "nombre": "Falda y botas", "personas": 2})
    a = codex_falso.ia.analizar(codex_falso.ruta, "look")
    assert (a.vistas[0].tipo, a.vistas[0].papel, a.personas, a.nombre) == ("falda", "abajo", 2, "Falda y botas")
    codex_falso.responde({**ANALISIS, "prendas": [{**VISTA, "tipo": "falda"}]})  # en mi foto del día no vale
    with pytest.raises(FalloIA):
        codex_falso.ia.analizar(codex_falso.ruta, "dia")


def test_productos_busca_en_la_web_y_no_repite(codex_falso):
    p = {"nombre": "Mocasín Finero", "marca": "Bexley", "tienda": "Bexley", "precio": 99, "url": "https://www.bexley.com/x.html", "imagen": None, "porque": "Suela de cuero."}
    codex_falso.responde({"productos": [p]})
    r, = codex_falso.ia.buscar_productos("Mocasines de ante marrones", ["Mango"], ["https://ya.com/visto"], ["cerrada.com"])
    texto = " ".join(codex_falso.args())
    assert r.tienda == "Bexley" and r.precio == 99 and 'web_search="live"' in texto and "https://ya.com/visto" in texto and "Mango" in texto and "cerrada.com" in texto


def test_mirar_productos(codex_falso):
    codex_falso.responde({"fotos": [{"numero": 1, "encaja": True, "sola": False}]})
    m, = codex_falso.ia.mirar_productos(codex_falso.ruta, "Mocasines", 1)
    assert m.encaja and not m.sola and "-i" in codex_falso.args()
