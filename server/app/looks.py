"""Cópiame este look: de la foto de otra persona a un outfit con mi ropa, diciendo en qué se diferencia y qué falta.

La foto no es un día ni una prenda. La IA la mira una vez; el parecido se calcula al abrirla, con la ropa que haya entonces.
"""
import io
import json
import re
from dataclasses import asdict, dataclass, field
from itertools import product
from urllib.parse import urljoin

import httpx
from PIL import Image

from . import fotos, prendas, tono, trabajos
from .db import transaccion
from .estilo import Pega, avisos
from .ia.base import Vista
from .outfits import _DEBAJO
from .prendas import Prenda
from .sugerencias import OBLIGATORIOS, ORDEN, colocadas
from .tiendas import pagina, red
from .tiendas.ficha import INDITEX, RECHAZAN, es_de, marca_de_url
from .trabajador import MANEJADORES, Contexto
from .vocabulario import AJENOS, TONOS

TRABAJO = "look"
IGUAL, LEJOS, INUTIL = 16, 48, 74  # coste de cambiar una pieza por otra: clavada, ya no es parecida, ni para salir del paso
OTRO_TIPO = 34
_GRAVE, _LEVE = 60, 15
_FIABLE = 18  # más lejos del tono que nombra la IA, lo medido es la luz de la foto y no la prenda
_DE_CERCA = 6  # opciones por zona que se combinan
_ALGO = {"arriba": "algo de arriba", "abajo": "algo de abajo", "calzado": "calzado", "capa": "una capa"}

# Cuánto cambia el papel de la pieza al ponerse otro tipo. Lo que no está aquí no hace el mismo papel
_CAMBIOS = {frozenset(par.split("/")): coste for coste, pares in {
    3: "pantalón/chino", 4: "camisa/blusa", 6: "camiseta de tirantes/top",
    9: "camiseta/camiseta de tirantes,camiseta/top,zapatos/mocasines,mocasines/bailarinas,falda/pantalón,falda/chino",
    13: "camiseta/polo,camisa/polo,jersey/sudadera,abrigo/gabardina,cazadora/sobrecamisa,cárdigan/sobrecamisa,chino/vaquero,falda/vaquero,zapatos/botas,zapatos/tacones,mocasines/tacones,botas/tacones,pantalón corto/bañador",
    17: "cazadora/plumífero,plumífero/chaleco,pantalón/vaquero,pantalón/pantalón de chándal,mocasines/botas,camiseta/blusa,falda/pantalón corto,zapatos/bailarinas",
    22: "abrigo/plumífero,americana/sobrecamisa,americana/cárdigan,americana/abrigo,camiseta/camisa,camiseta/sudadera,polo/jersey,vaquero/pantalón de chándal,chino/pantalón de chándal,zapatillas/zapatos,zapatillas/bailarinas,cazadora/chaleco",
    27: "camiseta/jersey,camisa/jersey,camisa/sudadera,polo/sudadera,abrigo/cazadora,gabardina/cazadora,zapatillas/mocasines,sandalias/mocasines,sandalias/bailarinas,sandalias/tacones",
    30: "zapatillas/botas",
}.items() for par in pares.split(",")}
_ENTEROS = {"vestido", "mono"}  # hacen de arriba y de abajo a la vez
_ANCHO = {"slim": 0, "a medida": 1, "recto": 1.5, "regular": 1.5, "cropped": 2, "boxy": 2.5, "relajado": 2.5, "cargo": 3, "oversize": 3.5, "ancho": 3.5, "balloon": 4, "parachute": 4}
_GROSOR = {"fino": 0, "medio": 1, "grueso": 2}
_DIBUJO = re.compile(r"ray|cuadr|flor|estampad|lunar|animal|leopard|camufl|print|mote|tartán|espiga", re.I)


@dataclass
class Medida:
    prenda: Prenda
    coste: float
    diferencias: list[str] = field(default_factory=list)
    lejos: bool = False  # ya no es parecida
    igual: bool = False


@dataclass
class Opcion:
    prenda_id: int
    diferencias: list[str]
    casa: str | None = None  # solo si no está en la mía de ahora


@dataclass
class Pieza:
    zona: str
    nivel: str  # igual, parecida, falta, otra_casa o no_se_ve
    vista: dict | None = None
    prenda_id: int | None = None
    diferencias: list[str] = field(default_factory=list)
    nota: str | None = None
    opciones: list[Opcion] = field(default_factory=list)


@dataclass
class Extra:
    tipo: str
    tono: str
    debajo: bool
    prenda_id: int | None


@dataclass
class Look:
    id: int
    foto_id: int
    enlace: str | None
    titulo: str | None
    creado: str
    procesado: bool
    aviso: str | None = None
    agotado: bool = False  # ya no se reintenta solo
    trabajo_id: int | None = None
    aviso_personas: str | None = None
    frase: str = ""
    prendas: list[int] = field(default_factory=list)
    falta: list[str] = field(default_factory=list)
    piezas: list[Pieza] = field(default_factory=list)
    extras: list[Extra] = field(default_factory=list)
    avisos: list[Pega] = field(default_factory=list)


# --- Parecido -----------------------------------------------------------------

def _tipos(a: str, b: str | None) -> int:
    if a == b:
        return 0
    if a in _ENTEROS:
        return 9
    return _CAMBIOS.get(frozenset((a, b or "")), 17 if a in AJENOS else OTRO_TIPO)


def _colores(a: str | None, b: str | None) -> tuple[float, float]:
    """Diferencia de luz y de color por separado: dos neutros se parecen más que un neutro y un color igual de claro."""
    if not a or not b:
        return 0, 0
    total, luz = tono.distancia(a, b), abs(tono.color(a)[0] - tono.color(b)[0])
    return luz, max(0, total ** 2 - luz ** 2) ** .5


def _tierra(hexa: str) -> bool:
    luz, viveza, matiz = tono.color(hexa)
    return 35 <= matiz <= 100 and viveza >= 5 and 20 < luz < 85


def _de_color(hexa: str) -> bool:
    return tono.color(hexa)[0] > 30 and tono.color(hexa)[1] > 14 and not _tierra(hexa)


def comparar(v: Vista, hexa: str | None, p: Prenda) -> Medida:
    """Cuánto cuesta que esa prenda haga el papel de la del look, si se queda lejos, y en qué se nota."""
    tipo = _tipos(v.tipo, p.tipo)
    luz, viveza = _colores(hexa, p.tono_hex)
    if v.tipo == p.tipo == "vaquero" or hexa and p.tono_hex and _tierra(hexa) and _tierra(p.tono_hex):
        viveza *= .6  # un vaquero por otro o un marrón por otro casi siempre valen
    elif hexa and p.tono_hex and any(_de_color(a) and tono.color(b)[1] < 8 for a, b in ((hexa, p.tono_hex), (p.tono_hex, hexa))):
        tipo += 15  # una pieza de color no hace de neutra, ni al revés
    color = min(60, ((.5 * luz) ** 2 + (1.7 * viveza) ** 2) ** .5)
    ancho = _ANCHO[p.corte] - _ANCHO[v.corte] if v.corte in _ANCHO and p.corte in _ANCHO and v.papel != "calzado" else 0
    grosor = _GROSOR[p.grosor] - _GROSOR[v.grosor] if v.grosor in _GROSOR and p.grosor in _GROSOR and v.papel != "calzado" else 0
    dibujo = bool(_DIBUJO.search(v.estampado or "")), bool(_DIBUJO.search(p.estampado or ""))
    coste = tipo + color + min(15, 5 * abs(ancho)) + 6 * abs(grosor) + 10 * (dibujo[0] != dibujo[1]) + 5 * abs((v.formalidad or 0) - (p.formalidad or 0) if v.formalidad and p.formalidad else 0)
    r = []
    if v.tipo != p.tipo and p.tipo:
        r.append(f"{p.tipo} en vez de {v.tipo}")
    if color > 9 and p.tono and p.tono != v.tono:
        r.append(f"en {p.tono} en vez de {v.tono}")
    if abs(ancho) >= 1:
        r.append(f"corte más {'ancho' if ancho > 0 else 'ceñido'}")
    if grosor:
        r.append(f"tejido más {'grueso' if grosor > 0 else 'fino'}")
    if dibujo[0] != dibujo[1]:
        r.append("con dibujo" if dibujo[1] else "sin el dibujo")
    lejos = coste > LEJOS or tipo >= OTRO_TIPO or luz > 45 or viveza > 30
    return Medida(p, coste + 12 * lejos, r, lejos, not r or coste <= IGUAL and color <= 9)


def _de_relleno(p: Prenda, vistas: list[Vista], zona: str) -> float:
    """Para lo que la foto no enseña: algo discreto y del mismo aire que lo demás."""
    formales = [v.formalidad for v in vistas if v.formalidad]
    aire = abs(p.formalidad - sum(formales) / len(formales)) if p.formalidad and formales else 1
    de_color = p.tono_hex is not None and tono.color(p.tono_hex)[1] > 15 and p.tipo != "vaquero"
    return 10 * aire + 12 * de_color + 8 * (zona == "arriba" and p.tipo not in _DEBAJO) - min(5, p.usos)


# --- Montar -------------------------------------------------------------------

def _repartir(vistas: list[Vista]) -> tuple[dict[str, Vista], list[Vista]]:
    """La pieza que manda en cada zona, y las demás. Arriba manda lo de fuera: la camisa de debajo de un jersey va aparte."""
    zonas: dict[str, Vista] = {}
    sobran = []
    vistas = [v for v in vistas if v.visibilidad != "tapada"]
    for v in sorted(vistas, key=lambda v: v.papel == "arriba" and v.tipo in _DEBAJO):
        if v.papel == "accesorio" or v.papel in zonas:
            sobran.append(v)
        else:
            zonas[v.papel] = v
    if "abajo" not in zonas and zonas.get("arriba") and zonas["arriba"].tipo in _ENTEROS:
        zonas["abajo"] = zonas["arriba"]
    return zonas, [v for v in vistas if any(v is s for s in sobran)]


def _nombre(p: Prenda) -> str:
    return p.nombre or p.tipo or "una prenda"


def _llamar(v: Vista, zona: str) -> str:
    if v.tono.startswith(v.tipo):  # «vaquero en vaquero medio» no
        return v.tono
    return f"{_ALGO[zona] if v.tipo in AJENOS else v.tipo}{f' en {v.tono}' if v.tono else ''}"


def montar(vistas: list[tuple[Vista, str | None]], armario: list[Prenda], casa: str, elegidas: dict[str, int | None]) -> dict:
    hexas = {id(v): h for v, h in vistas}
    zonas, sobran = _repartir([v for v, _ in vistas])
    if not zonas:
        return {"frase": "No veo ropa que copiar en esta foto. Prueba con otra en la que se vea el conjunto."}
    por_id = {p.id: p for p in armario}
    lista: dict[str, list[Medida]] = {}  # de menos a más coste, lo de esta casa primero
    for z in (z for z in ORDEN if z in zonas or z in OBLIGATORIOS):
        v = zonas.get(z)
        medidas = [comparar(v, hexas[id(v)], p) if v else Medida(p, _de_relleno(p, list(zonas.values()), z)) for p in armario if p.papel == z]
        lista[z] = sorted(medidas, key=lambda m: (m.prenda.casa != casa, m.coste, m.prenda.id))

    posibles = []
    for z, medidas in lista.items():
        if z in elegidas and (elegidas[z] is None or elegidas[z] in {m.prenda.id for m in medidas}):
            posibles.append([(0, next((m.prenda for m in medidas if m.prenda.id == elegidas[z]), None))])
            continue
        aqui = [(m.coste, m.prenda) for m in medidas if m.prenda.casa == casa][:_DE_CERCA]
        if z not in OBLIGATORIOS:  # sin nada que se le acerque, mejor sin capa que con una que no pinta nada
            aqui = [(c, p) for c, p in aqui if c <= INUTIL] + [(INUTIL, None)]
        posibles.append(aqui or [(0, None)])
    mejor, menos = (), float("inf")
    for combinacion in sorted(product(*posibles), key=lambda c: sum(x[0] for x in c)):
        coste = sum(x[0] for x in combinacion)
        if coste >= menos:
            break
        coste += sum(_GRAVE if a.grave else _LEVE for a in avisos([p for _, p in combinacion if p]))
        if coste < menos:
            mejor, menos = combinacion, coste
    puesta = dict(zip(lista, (p for _, p in mejor)))
    outfit = colocadas([p for p in puesta.values() if p])

    piezas, falta = [], []
    for z, medidas in lista.items():
        v, p = zonas.get(z), puesta[z]
        suya = next((m for m in medidas if p and m.prenda.id == p.id), None)
        aqui, fuera = [m for m in medidas if m.prenda.casa == casa], [m for m in medidas if m.prenda.casa != casa]
        if v is None:
            nivel, nota = "no_se_ve", None
        else:
            cerca = suya or (aqui[0] if aqui else None)
            nivel, nota = "falta" if not cerca or cerca.lejos else "igual" if cerca.igual else "parecida", None
            if nivel == "falta" and z not in elegidas and fuera and not fuera[0].lejos:
                nivel, nota = "otra_casa", f"En {fuera[0].prenda.casa} tienes una que sí: {_nombre(fuera[0].prenda)}" if fuera[0].prenda.casa else None
            if nivel == "falta":
                falta.append(_llamar(v, z))
        if z not in elegidas and p and aqui and aqui[0].prenda.id != p.id:
            primera = aqui[0].prenda
            pegas = [a for a in avisos([primera, *(x for x in outfit if x.papel != z)]) if a not in avisos(outfit)]
            nota = f"{_nombre(primera)} se parece más, pero no pega con el resto" + (f". {pegas[0].texto}" if pegas else "")
        ofrecidas = aqui[:4] + [m for m in fuera[:1] if v and (not aqui or m.coste < aqui[0].coste - 5)]
        if suya and suya not in ofrecidas:
            ofrecidas = [suya, *ofrecidas]
        piezas.append(Pieza(z, nivel, asdict(v) if v else None, p.id if p else None, suya.diferencias if suya else [], nota,
                            [Opcion(m.prenda.id, m.diferencias, m.prenda.casa if m.prenda.casa != casa else None) for m in ofrecidas]))

    extras = []
    for v in sobran:
        if v.tipo == "otro accesorio":  # una maleta, una pulsera: no dice nada de cómo vestirse
            continue
        medidas = [comparar(v, hexas[id(v)], p) for p in armario if p.papel == v.papel and p.casa == casa and p not in outfit]
        mejor_extra = min(medidas, key=lambda m: m.coste, default=None)
        extras.append(Extra(v.tipo, v.tono, v.papel in ("arriba", "capa"), mejor_extra.prenda.id if mejor_extra and not mejor_extra.lejos else None))
    return {"prendas": [p.id for p in outfit], "avisos": avisos(outfit), "piezas": piezas, "falta": falta, "extras": extras, "frase": _frase(zonas, piezas, falta)}


def _frase(zonas: dict[str, Vista], piezas: list[Pieza], falta: list[str]) -> str:
    vistas = [p for p in piezas if p.vista]
    if falta:
        r = [f"Te falta: {', '.join(falta)}.", *(["He puesto lo más cercano."] if any(p.nivel == "falta" and p.prenda_id for p in piezas) else [])]
    elif any(p.nivel == "otra_casa" for p in vistas):
        r = ["Lo tienes, pero repartido entre casas."]
    else:
        r = ["Lo tienes casi clavado." if all(p.nivel == "igual" for p in vistas) else "Te sale con lo que tienes."]
    if zonas.get("arriba") and zonas["arriba"].tipo in _ENTEROS:
        r.append(f"El {zonas['arriba'].tipo} lo hago con dos piezas.")
    ocultas = [{"arriba": "lo de debajo" if "capa" in zonas else "lo de arriba", "abajo": "el pantalón", "calzado": "el calzado"}[p.zona] for p in piezas if p.nivel == "no_se_ve"]
    if ocultas:
        r.append(f"En la foto no se ve {' ni '.join(ocultas)}: he puesto algo que pega.")
    return " ".join(r)


# --- Guardar y leer -----------------------------------------------------------

def _armario(con) -> tuple[list[Prenda], str]:
    return prendas.buscar(con), prendas.casa_actual(con)


def _look(con, f, armario: tuple[list[Prenda], str]) -> Look:
    trabajo = con.execute("SELECT id, estado, error FROM trabajos WHERE clave = ? AND estado != 'hecho'", (f"look:{f['id']}",)).fetchone()
    l = Look(f["id"], f["foto_id"], f["enlace"], f["titulo"], f["creado"], bool(f["procesado"]))
    if not l.procesado:
        if trabajo:
            l.aviso, l.agotado, l.trabajo_id = trabajo["error"], trabajo["estado"] == "error", trabajo["id"]
        return l
    vistas = []
    for v in json.loads(f["vistas"]):
        hexa = v.pop("tono_hex")
        vistas.append((Vista(**v), hexa))
    for campo, valor in montar(vistas, *armario, json.loads(f["elegidas"])).items():
        setattr(l, campo, valor)
    if (f["personas"] or 0) > 1:
        l.aviso_personas = "Salen varias personas: he mirado a la que más se ve. Si querías otra, recorta la foto y súbela."
    return l


def obtener(con, look_id: int) -> Look:
    f = con.execute("SELECT * FROM looks WHERE id = ?", (look_id,)).fetchone()
    if not f:
        raise LookupError(f"No existe el look {look_id}")
    return _look(con, f, _armario(con))


def listar(con) -> list[Look]:
    armario = _armario(con)
    return [_look(con, f, armario) for f in con.execute("SELECT * FROM looks ORDER BY id DESC").fetchall()]


def recibir(con, contenido: bytes, clave: str, enlace: str | None = None) -> Look:
    with transaccion(con):
        foto = fotos.guardar(con, contenido, "look", "mia", clave=f"look:{clave}")
        con.execute("INSERT INTO looks (foto_id, enlace) VALUES (?, ?) ON CONFLICT(foto_id) DO NOTHING", (foto.id, enlace))
        look_id = con.execute("SELECT id FROM looks WHERE foto_id = ?", (foto.id,)).fetchone()["id"]
        trabajos.encolar(con, TRABAJO, {"look_id": look_id}, f"look:{look_id}")
    return obtener(con, look_id)


def elegir(con, look_id: int, zona: str, prenda_id: int | None) -> Look:
    with transaccion(con):
        f = con.execute("SELECT elegidas FROM looks WHERE id = ?", (look_id,)).fetchone()
        if not f:
            raise LookupError(f"No existe el look {look_id}")
        if zona not in (*OBLIGATORIOS, "capa"):
            raise ValueError("zona: arriba, capa, abajo o calzado")
        if prenda_id is None and zona != "capa":
            raise ValueError("Solo se puede quitar la capa")
        if prenda_id is not None and ((p := prendas.obtener(con, prenda_id)).papel != zona or p.estado != "activa"):
            raise ValueError("Esa prenda no va ahí")
        con.execute("UPDATE looks SET elegidas = ? WHERE id = ?", (json.dumps({**json.loads(f["elegidas"]), zona: prenda_id}), look_id))
    return obtener(con, look_id)


def borrar(con, look_id: int) -> None:
    with transaccion(con):
        foto_id = obtener(con, look_id).foto_id
        con.execute("DELETE FROM looks WHERE id = ?", (look_id,))
        con.execute("DELETE FROM trabajos WHERE clave = ? AND estado != 'en_curso'", (f"look:{look_id}",))
        fotos.borrar(con, foto_id)


# --- Traer la foto de un enlace -----------------------------------------------

NO_DEJA = "No he podido sacar la foto de ahí. Cópiala y pégala, o sube una captura."


def _es_imagen(contenido: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(contenido)):
            return True
    except Exception:
        return False


def _bajar(url: str) -> bytes:
    """La imagen del enlace o, si es una página, la que ella misma ofrece para compartir. Un solo intento: si no deja, no se insiste."""
    contenido = red.descargar_imagen(url)
    if _es_imagen(contenido):
        return contenido
    metas = pagina.desde_html(url, contenido.decode("utf-8", "replace"), "").metas
    imagen = metas.get("og:image") or metas.get("twitter:image")
    if not imagen or not _es_imagen(contenido := red.descargar_imagen(urljoin(url, imagen))):
        raise ValueError("La página no ofrece ninguna foto")
    return contenido


def recibir_enlace(con, url: str) -> Look:
    url = url.strip()
    if "://" not in url and "." in url:
        url = f"https://{url}"
    if not url.startswith("https://"):
        raise ValueError("Pega un enlace que empiece por https://")
    if marca_de_url(url) in RECHAZAN or any(es_de(url, fotos_en) for _, fotos_en, _ in INDITEX.values()):
        raise ValueError(NO_DEJA)
    try:
        contenido = _bajar(url)
    except (ValueError, KeyError, httpx.HTTPError, httpx.InvalidURL) as e:
        raise ValueError(NO_DEJA) from e
    return recibir(con, contenido, url, url)


# --- Trabajo ------------------------------------------------------------------

def mirar_foto(ctx: Contexto, look_id: int) -> None:
    con = ctx.con
    f = con.execute("SELECT * FROM looks WHERE id = ? AND procesado = 0", (look_id,)).fetchone()
    if not f:
        return
    foto = fotos.obtener(con, f["foto_id"])
    analisis = ctx.ia.analizar(fotos.para_ia(foto, ctx.ajustes.tapar_cara), "look")
    if not foto.ruta.exists():  # la han borrado mientras la IA la miraba
        return
    vistas = [{**asdict(v), "tono_hex": _tono(foto, v)} for v in analisis.vistas]
    con.execute("UPDATE looks SET procesado = 1, vistas = ?, titulo = ?, personas = ? WHERE id = ?",
                (json.dumps(vistas, ensure_ascii=False), analisis.nombre, analisis.personas, look_id))


def _tono(foto: fotos.Foto, v: Vista) -> str | None:
    """El color medido, si cuadra con lo que ve la IA. En una foto de calle hay sol de tarde, sombras y manos por medio, y ella eso lo descuenta."""
    visto = TONOS.get(v.tono)
    if not v.caja:
        return visto
    hexa = tono.medir(foto.ruta, "look", v.caja, v.tono)
    return visto if visto and tono.distancia(hexa, visto) > _FIABLE else hexa


MANEJADORES[TRABAJO] = lambda ctx, c: mirar_foto(ctx, c["look_id"])
