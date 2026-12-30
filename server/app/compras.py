"""¿Me lo compro? y qué me falta: para qué serviría una prenda en este armario, sin IA.

Contar outfits engaña: con 19 partes de arriba, cualquier pantalón abre decenas. Lo que se mide es cuántos días le tocaría salir:
se recorre lo que ya hay en las otras zonas y, en cada conjunto, el sitio se reparte entre todo lo que pega con él.
Un pantalón más entre cuatro sale uno de cada seis días; una camiseta más entre diecinueve, uno de cada veinte.
"""
import json
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from itertools import combinations, product
from pathlib import Path
from statistics import median
from typing import Iterable, Literal

from . import altas, estilos, fotos, ideas, prendas
from .altas import ResultadoAlta
from .db import transaccion
from .estilo import avisos
from .estilos import Encaje, Pauta
from .prendas import Prenda
from .sugerencias import OBLIGATORIOS, colocadas, de_temporada, estacion, ids_de
from .tono import distancia
from .trabajador import Contexto
from .vocabulario import TIPOS, TONOS, normal

ESTACIONES = {"invierno": date(2026, 1, 15), "primavera": date(2026, 4, 15), "verano": date(2026, 7, 15), "otoño": date(2026, 10, 15)}
FRIO = {"invierno": 1, "primavera": .5, "verano": 0, "otoño": .5}  # parte de los días en que hace falta algo encima
SEMANA = 1 / 7          # lo que se compra debería salir al menos una vez por semana cuando toca
RARA_VEZ = 1 / 14
CONFUNDEN = 14          # arriba y abajo casi del mismo color, sin serlo, parecen un error
CASI_IGUAL, PARECIDO = 14, 26  # distancia entre tonos
OLVIDO = timedelta(days=60)
DIAS_PARA_OLVIDAR = 20  # con menos días apuntados, que algo no conste no quiere decir que no se use
MAX_HUECOS = 5
POR_ZONA = 2            # nadie sale a comprar tres pares de zapatos
SE_REPITE = .5          # un abrigo se lleva varios días seguidos sin que se note: hacen falta menos
ZONA = {"arriba": ("parte de arriba", "partes de arriba"), "abajo": ("pantalón", "pantalones"), "calzado": ("par de calzado", "pares de calzado"), "capa": ("abrigo o chaqueta", "abrigos y chaquetas")}
NADA = {"arriba": "nada de arriba", "abajo": "ningún pantalón", "calzado": "calzado", "capa": "ningún abrigo"}
PLURAL = {"camiseta de tirantes": "camisetas de tirantes", "jersey": "jerséis", "pantalón": "pantalones", "pantalón de chándal": "pantalones de chándal", "pantalón corto": "pantalones cortos",
          "bañador": "bañadores", "cinturón": "cinturones", "reloj": "relojes", "zapatos": "zapatos de cordones", "otro accesorio": "otros accesorios"}
_FAMILIAS = [{"pantalón", "chino"}, {"zapatos", "mocasines"}, {"camiseta", "camiseta de tirantes"}, {"cazadora", "sobrecamisa"}, {"abrigo", "gabardina"}, {"jersey", "sudadera"}, {"pantalón", "vaquero"}]
_ANCHOS = {"relajado", "ancho", "balloon", "cargo", "parachute", "oversize", "boxy"}
_PISTAS = {"jean": "vaquero", "jeans": "vaquero", "vaqueros": "vaquero", "denim": "vaquero", "pantalones": "pantalón", "chinos": "chino", "bermuda": "pantalón corto", "bermudas": "pantalón corto", "shorts": "pantalón corto",
           "zapatilla": "zapatillas", "sneakers": "zapatillas", "deportivas": "zapatillas", "zapato": "zapatos", "mocasin": "mocasines", "bota": "botas", "botines": "botas", "blazer": "americana", "chaqueta": "cazadora",
           "sueter": "jersey", "cardigan": "cárdigan", "hoodie": "sudadera", "trench": "gabardina", "parka": "plumífero", "anorak": "plumífero"}
_LIGERAS = {"cárdigan", "chaleco", "americana", "sobrecamisa"}  # van sobre una camisa o una camiseta, y no son un abrigo
_DIBUJO = ("text", "raya", "cuadro", "motivo", "dibujo", "grafic", "estampad", "flor", "letra")


@dataclass
class Parecida:
    id: int
    casi_igual: bool
    diferencias: list[str]


@dataclass
class ConQue:
    papel: str
    pegan: list[int]
    total: int


@dataclass
class Choque:
    id: int
    motivo: str


@dataclass
class DeEstilo(Encaje):
    pauta: str = ""


@dataclass
class SiFuera:
    papel: str
    tienes: int
    cada: int
    valor: Literal["si", "no"]


@dataclass
class Veredicto:
    valor: Literal["si", "depende", "no", "pendiente"]
    titulo: str
    frase: str
    motivos: list[str] = field(default_factory=list)
    cada: int | None = None                       # uno de cada tantos días
    abre: int | None = None
    pega: list[ConQue] = field(default_factory=list)
    no_pega: list[Choque] = field(default_factory=list)
    parecidas: list[Parecida] = field(default_factory=list)
    rescata: list[int] = field(default_factory=list)
    ejemplos: list[list[int]] = field(default_factory=list)
    estilo: list[DeEstilo] = field(default_factory=list)
    faltan: list[str] = field(default_factory=list)
    si_fuera: list[SiFuera] = field(default_factory=list)  # mientras no se sabe qué es


@dataclass
class Hueco:
    prenda: Prenda       # posible, no del armario: lleva número negativo
    zona: str            # cómo va esa zona: es el mismo motivo para todas las suyas
    porque: str
    cada: int | None
    ejemplos: list[list[int]]
    deseadas: list[int]  # las que ya quiere y lo taparían
    ideas: list[ideas.Idea]  # productos concretos, si ya se han buscado
    busqueda: ideas.Busqueda


# --- Qué pega con qué ----------------------------------------------------------

def basicos() -> list[Prenda]:
    """El catálogo de posibles compras."""
    filas = json.loads(Path(__file__).with_name("basicos.json").read_text())
    return [_posible(-i, **f) for i, f in enumerate(filas, 1)]


def posible(con, nombre: str) -> Prenda:
    """Una compra posible por su nombre: del catálogo o de lo que pide una pauta."""
    de_pautas = (_de_la_pauta(tipo, pauta) for pauta in estilos.listar(con) for tipo in pauta.si.get("tipo", []))
    if p := next((x for x in (*basicos(), *de_pautas) if x.nombre == nombre), None):
        return p
    raise LookupError(f"No sé qué es «{nombre}»")


def _posible(id: int, tipo: str, tono: str, **datos) -> Prenda:
    return Prenda(id=id, estado="deseada", tipo=tipo, papel=TIPOS[tipo], tono=tono, tono_hex=TONOS[tono], logo="ninguno", estampado="liso", **datos)


def vale(p: Prenda, epoca: str) -> bool:
    if p.papel == "capa" and p.tipo not in _LIGERAS:  # un cortavientos fino no quita el frío de enero, aunque un jersey de otoño sí se lleve
        return FRIO[epoca] > 0 and (not p.temporadas or epoca in p.temporadas)
    return de_temporada([p], ESTACIONES[epoca])


def choque(a: Prenda, b: Prenda) -> str | None:
    """Por qué no se pondrían juntas."""
    if graves := [x.texto for x in avisos([a, b]) if x.grave]:
        return graves[0]
    if a.formalidad and b.formalidad and 1 in (a.formalidad, b.formalidad) and max(a.formalidad, b.formalidad) > 2:
        return "Una es de hacer deporte y la otra no"
    # De negro entero o con un vaquero no pasa: son conjuntos de siempre
    de_siempre = "vaquero" in (a.tipo, b.tipo) or all((x.tono or "").startswith("negro") for x in (a, b))
    if {a.papel, b.papel} == {"arriba", "abajo"} and a.tono_hex and b.tono_hex and not de_siempre and distancia(a.tono_hex, b.tono_hex) < CONFUNDEN:
        return "Arriba y abajo quedarían casi del mismo color"
    ligera, debajo = (a, b) if a.papel == "capa" else (b, a)
    if ligera.tipo in _LIGERAS and debajo.tipo in ("sudadera", "jersey") and not (ligera.tipo in ("americana", "sobrecamisa") and debajo.tipo == "jersey"):
        return "No cabe una encima de la otra"
    return None


class Armario:
    """Lo que hay en cada zona y cómo se combina. Vale para el de verdad y para uno supuesto."""

    def __init__(self, lista: Iterable[Prenda], pares: dict | None = None):
        self.prendas = list(lista)
        self.zonas = {z: [p for p in self.prendas if p.papel == z] for z in (*OBLIGATORIOS, "capa")}
        self._pares = {} if pares is None else pares

    def con(self, p: Prenda) -> "Armario":
        return Armario([*self.prendas, p], self._pares)

    def afinidad(self, a: Prenda, b: Prenda) -> float:
        """0 si no se pondrían juntas, y la mitad si una es bastante más arreglada que la otra."""
        k = (min(a.id, b.id), max(a.id, b.id))
        if k not in self._pares:
            lejos = a.formalidad and b.formalidad and abs(a.formalidad - b.formalidad) > 1
            self._pares[k] = 0 if choque(a, b) else .5 if lejos else 1
        return self._pares[k]

    def _con_todo(self, p: Prenda, conjunto: Iterable[Prenda]) -> float:
        return min(self.afinidad(p, x) for x in conjunto)

    def a_la_vez(self, p: Prenda, papel: str) -> list[Prenda]:
        """Lo de esa zona que se lleva en la misma época que ella."""
        return [m for m in self.zonas[papel] if m.id != p.id and any(vale(p, e) and vale(m, e) for e in ESTACIONES)]

    def _conjuntos(self, papel: str, epoca: str | None = None) -> list[tuple[Prenda, ...]]:
        """Lo que se puede llevar en las otras zonas. Una zona vacía no cuenta: si no, un armario a medias no serviría."""
        otras = [l for z in OBLIGATORIOS if z != papel and (l := [x for x in self.zonas[z] if epoca is None or vale(x, epoca)])]
        return [c for c in product(*otras) if c and all(self.afinidad(a, b) for a, b in combinations(c, 2))]

    def toca(self, p: Prenda, epoca: str) -> float | None:
        """De cada día, qué parte le tocaría a esta prenda si el sitio se repartiera entre lo que pega."""
        if not vale(p, epoca):
            return None
        rivales = [r for r in self.zonas[p.papel] if r.id != p.id and vale(r, epoca)]
        conjuntos = self._conjuntos(p.papel, epoca)
        partes = [(s := self._con_todo(p, c)) and s / (s + sum(self._con_todo(r, c) for r in rivales)) for c in conjuntos]
        return sum(partes) / len(partes) * (FRIO[epoca] if p.papel == "capa" else 1) if partes else None

    def abre(self, p: Prenda) -> int:
        """Outfits sin abrigo en los que entra, en cualquier época."""
        return sum(self._con_todo(p, c) > 0 for c in self._conjuntos(p.papel))

    def cuenta(self, p: Prenda) -> bool:
        """Si es una opción de verdad en su zona: unas zapatillas de correr no visten un armario."""
        conjuntos = self._conjuntos(p.papel)
        return not conjuntos or p.formalidad != 1 and self.abre(p) * 3 >= len(conjuntos)


def _parte(armario: Armario, p: Prenda, epocas: Iterable[str]) -> float | None:
    """La media en las épocas en que se lleva."""
    partes = [x for e in epocas if (x := armario.toca(p, e)) is not None]
    return sum(partes) / len(partes) if partes else None


# --- Qué se parece a qué ---------------------------------------------------------

def _parentesco(a: Prenda, b: Prenda) -> float:
    if a.papel != b.papel or not a.tipo or not b.tipo:
        return 0
    return 1 if a.tipo == b.tipo else .8 if any({a.tipo, b.tipo} <= f for f in _FAMILIAS) else .3


def parecido(a: Prenda, b: Prenda) -> float:
    """De 0 a 1. Lo que no se sabe cuenta como a medias."""
    tono = max(0, 1 - distancia(a.tono_hex, b.tono_hex) / 40) if a.tono_hex and b.tono_hex else .5
    corte = .5 if not a.corte or not b.corte else float((a.corte in _ANCHOS) == (b.corte in _ANCHOS))
    vestir = .5 if not a.formalidad or not b.formalidad else max(0, 1 - abs(a.formalidad - b.formalidad) / 2)
    return _parentesco(a, b) * (.6 * tono + .2 * corte + .2 * vestir)


def _diferencias(p: Prenda, otra: Prenda) -> list[str]:
    """En qué cambia la que ya tiene."""
    r = []
    if p.tipo != otra.tipo and otra.tipo:
        r.append(otra.tipo)
    if p.tono_hex and otra.tono_hex and distancia(p.tono_hex, otra.tono_hex) >= CASI_IGUAL and otra.tono:
        r.append(otra.tono)
    if p.corte and otra.corte and p.corte != otra.corte:
        r.append(f"corte {otra.corte}")
    if p.tejido and otra.tejido and p.tejido != otra.tejido:
        r.append(otra.tejido)
    if _con_dibujo(p) != _con_dibujo(otra):
        r.append("con dibujo o texto" if _con_dibujo(otra) else "sin dibujo")
    return r


def _con_dibujo(p: Prenda) -> bool:
    """Un canalé o unos ochos son textura, no dibujo. Un logo pequeño tampoco cuenta."""
    texto = normal(p.estampado or "")
    return not texto.startswith(("liso", "lisa")) and any(x in texto for x in _DIBUJO)


def _mismo_color(a: Prenda, b: Prenda) -> bool:
    if a.tono and b.tono and a.tono.split()[0] == b.tono.split()[0] in ("negro", "blanco"):
        return True
    return bool(a.tono_hex and b.tono_hex) and distancia(a.tono_hex, b.tono_hex) < CASI_IGUAL


def _de_azul(p: Prenda) -> bool:
    return (p.tono or "").startswith(("azul", "vaquero"))


def parecidas(p: Prenda, mias: Iterable[Prenda]) -> list[Parecida]:
    r = []
    for m in mias:
        if m.id == p.id or _parentesco(p, m) < .8:
            continue
        if not p.tono_hex or not m.tono_hex:
            if p.tipo == m.tipo:
                r.append((50, Parecida(m.id, False, _diferencias(p, m))))
            continue
        d = distancia(p.tono_hex, m.tono_hex)
        dif = _diferencias(p, m)
        otro_corte = p.corte and m.corte and (p.corte in _ANCHOS) != (m.corte in _ANCHOS)
        vestir = p.formalidad and m.formalidad and abs(p.formalidad - m.formalidad) > 1
        otro_grosor = p.grosor and m.grosor and p.grosor != m.grosor
        igual = d < CASI_IGUAL and p.tipo == m.tipo and not (otro_corte or vestir or otro_grosor) and _con_dibujo(p) == _con_dibujo(m)
        # Un marino oscuro mide cerca de un negro, pero nadie los tiene por parecidos. Y un segundo plumífero hace lo mismo que el primero, sea del color que sea
        if igual or d < (PARECIDO if _de_azul(p) == _de_azul(m) else CASI_IGUAL) or p.papel == "capa" and p.tipo == m.tipo:
            r.append((d - 100 * igual, Parecida(m.id, igual, dif)))
    return [x for _, x in sorted(r, key=lambda x: x[0])][:4]


# --- Ejemplos --------------------------------------------------------------------

def _parejas_buenas(con) -> Counter:
    """Lo que ya se ha visto junto en outfits pensados o que gustan."""
    r = Counter()
    for f in con.execute("SELECT clave, valor FROM sugerencias"):
        for par in combinations(sorted(ids_de(f["clave"])), 2):
            r[par] += -1 if f["valor"] == "no" else 2 if f["valor"] == "gusta" else 1
    return r


def ejemplos(armario: Armario, p: Prenda, parejas: Counter, epoca: str, puestas: Counter | None = None, cuantos: int = 3) -> list[list[int]]:
    """Unos pocos outfits con ella, de los que se pondría cualquiera. `puestas`: lo que ya ha salido en otros, para no enseñar siempre lo mismo."""
    if not vale(p, epoca):
        epoca = next((e for e in ESTACIONES if vale(p, e)), epoca)
    conjuntos = [c for c in armario._conjuntos(p.papel, epoca) if armario._con_todo(p, c)]
    if any(not armario.zonas[z] and z != p.papel for z in OBLIGATORIOS):
        return []  # medio outfit no enseña nada
    if p.papel != "capa" and FRIO[epoca]:
        capas = [x for x in armario.zonas["capa"] if vale(x, epoca) and armario.afinidad(p, x)]
        conjuntos += [(*c, x) for c in conjuntos for x in capas if armario._con_todo(x, c)]
    puestas = Counter() if puestas is None else puestas

    def nota(c) -> float:
        todo = [p, *c]
        vestir = [x.formalidad for x in todo if x.formalidad]
        zona = {x.papel: x for x in todo}
        contraste = min(distancia(a.tono_hex, b.tono_hex), 40) / 40 if (a := zona["arriba"]).tono_hex and (b := zona["abajo"]).tono_hex else .5
        gordas = sum(x.grosor == "grueso" for x in todo if x.papel in ("arriba", "capa"))
        conocidas = [parejas[tuple(sorted((a.id, b.id)))] for a, b in combinations(c, 2)]
        return (contraste - .6 * (max(vestir) - min(vestir) if vestir else 0) - (gordas > 1) - (min(vestir, default=2) == 1) - len(avisos(todo)) + .5 * sum(max(-2, min(1, n)) for n in conocidas) / len(conocidas)
                - 1.2 * sum(puestas[x.id] for x in c if x.papel != "calzado") - .5 * sum(puestas[x.id] for x in c if x.papel == "calzado") + (.4 if ("capa" in zona) == (FRIO[epoca] == 1) else 0))

    r = []
    for _ in range(cuantos):
        if not (quedan := [c for c in conjuntos if [x.id for x in colocadas([p, *c])] not in r]):
            break
        mejor = max(quedan, key=lambda c: (nota(c), [-x.id for x in c]))
        puestas.update(x.id for x in mejor)
        r.append([x.id for x in colocadas([p, *mejor])])
    return r


# --- En palabras -----------------------------------------------------------------

def _cada(parte: float) -> int:
    return max(1, round(1 / parte)) if parte else 0


def _de_cada(cada: int, cuando: str = "") -> str:
    return ("casi todos los días" if cada <= 1 else f"uno de cada {cada} días") + cuando


def _plural(tipo: str) -> str:
    return PLURAL.get(tipo, tipo if tipo.endswith("s") else tipo + "s")


def _tienes(armario: Armario, papel: str) -> str:
    n = len(armario.zonas[papel])
    return f"{n} {ZONA[papel][n != 1]}"


def _mias(con) -> list[Prenda]:
    """Su ropa. La casa solo se queda puesta si es otra: es lo único que hay que contarle."""
    aqui = prendas.casa_actual(con)
    return [replace(p, casa=None) if p.casa == aqui else p for p in prendas.buscar(con)]


def _nombres(lista: list[Prenda]) -> str:
    textos = [f"«{p.nombre or p.tipo}»" + (f" (en «{p.casa}»)" if p.casa else "") for p in lista]
    return textos[0] if len(textos) == 1 else f"{', '.join(textos[:-1])} y {textos[-1]}"


def _cuando(p: Prenda) -> str:
    """Si no es de todo el año, la frecuencia solo habla de su época."""
    epocas = [e for e in ESTACIONES if vale(p, e)]
    return f" en {' y '.join(epocas)}" if 0 < len(epocas) < 3 else ""


def _reparto(armario: Armario, p: Prenda) -> str:
    """Por qué esa zona va corta o sobrada, contando solo lo que se lleva a la vez que ella."""
    papel = p.papel
    otra = "abajo" if papel == "arriba" else "arriba"
    suyas, otras = armario.a_la_vez(p, papel), armario.a_la_vez(p, otra)
    if papel == "capa":
        frio = "invierno" if vale(p, "invierno") else "entretiempo"
        suyas = [m for m in armario.zonas["capa"] if vale(m, "invierno" if frio == "invierno" else "primavera") and (m.tipo in _LIGERAS) == (p.tipo in _LIGERAS)]
        if suyas:
            return f"para {frio} tienes {_nombres(suyas)}"
        if p.tipo not in _LIGERAS:
            return f"no tienes ningún abrigo de {frio}"
        return "para encima solo tienes abrigos y cazadoras" if armario.zonas["capa"] else "no tienes nada para ponerte encima"
    if not suyas:
        return f"no tienes otro {ZONA[papel][0]} para esa época"
    de_epoca = "" if len(suyas) == len(armario.zonas[papel]) else f"{_cuando(p)}".replace(" en ", " de ", 1)
    texto = f"tienes {len(suyas)} {ZONA[papel][len(suyas) != 1]}{de_epoca} para {len(otras)} {ZONA[otra][len(otras) != 1]}"
    if flojas := [m for m in suyas if not de_epoca and not armario.cuenta(m)]:
        una = len(flojas) == 1
        texto += f", y {_nombres(flojas)} {('solo vale' if una else 'solo valen') + ' para ir deportivo' if all(m.formalidad == 1 for m in flojas) else ('pega' if una else 'pegan') + ' con muy poco'}"
    return texto


# --- ¿Me lo compro? --------------------------------------------------------------

def adivinar_tipo(p: Prenda) -> str | None:
    """Por el nombre o el enlace, mientras nadie ha mirado la foto."""
    for texto in (p.nombre, p.enlace and p.enlace.split("//")[-1].partition("/")[2]):
        palabras = "".join(c if c.isalnum() else " " for c in normal(texto or "")).split()
        for tipo in sorted(TIPOS, key=len, reverse=True):
            if f" {normal(tipo)} " in f" {' '.join(palabras)} ":
                return tipo
        if tipo := next((_PISTAS[x] for x in palabras if x in _PISTAS), None):
            return tipo
    return None


def si_fuera(armario: Armario) -> list[SiFuera]:
    """Cuánto saldría una prenda corriente de cada zona: lo que ya se puede decir sin saber cuál es."""
    r = []
    for papel in ("abajo", "calzado", "arriba", "capa"):
        partes = [x for b in basicos() if b.papel == papel and (x := _parte(armario, b, ESTACIONES)) is not None]
        if partes and (parte := median(partes)):
            r.append(SiFuera(papel, len(armario.zonas[papel]), _cada(parte), "si" if parte >= SEMANA else "no"))
    return r


def veredicto(con, prenda_id: int, hoy: date) -> Veredicto:
    p = prendas.obtener(con, prenda_id)
    mias = [m for m in _mias(con) if m.id != p.id]
    armario = Armario(mias)
    faltan = [d for d in ("tipo", "tono") if not getattr(p, d) and not (d == "tono" and p.tono_hex)]
    supuesto = None if p.papel else adivinar_tipo(p)
    if tipo := supuesto:
        p = replace(p, tipo=tipo, papel=TIPOS[tipo])
    if not p.papel:
        return Veredicto("pendiente", "Todavía no sé qué es", "En cuanto lo sepa te digo si te hace falta.", faltan=faltan, si_fuera=si_fuera(armario))
    v = _juzgar(con, p, armario, faltan, hoy)
    if supuesto:
        v.motivos.insert(0, f"Aún no he visto la foto: por el nombre creo que es de tipo «{supuesto}».")
    v.faltan = faltan
    v.estilo = [DeEstilo(e.nivel, e.a_favor, e.en_contra, e.sin_saber, pauta.nombre) for pauta in estilos.listar(con) for e in [estilos.evaluar(p, pauta)]]
    return v


def _juzgar(con, p: Prenda, armario: Armario, faltan: list[str], hoy: date) -> Veredicto:
    mapa = {m.id: m for m in armario.prendas}
    parecen = parecidas(p, armario.prendas)
    iguales = [mapa[x.id] for x in parecen if x.casi_igual]
    del_tipo = [m for m in armario.prendas if m.tipo == p.tipo]
    if p.papel == "accesorio":
        if iguales:
            return Veredicto("no", "No te hace falta", f"Ya tienes {_nombres(iguales)}, casi igual.", parecidas=parecen)
        frase = f"Ya tienes {len(del_tipo)} {_plural(p.tipo) if len(del_tipo) > 1 else p.tipo}." if del_tipo else f"No tienes {_plural(p.tipo)}."
        return Veredicto("depende", "Eso es cosa de gusto", f"{frase} Los accesorios no los cuento al combinar, así que no sé decirte más.", parecidas=parecen)

    otras = [z for z in OBLIGATORIOS if z != p.papel]
    vacias = [z for z in otras if not armario.zonas[z]]
    if len(vacias) == len(otras):
        return Veredicto("pendiente", "Aún no puedo decírtelo", f"Mete antes en el armario algo de {' y '.join({'arriba': 'arriba', 'abajo': 'abajo', 'calzado': 'calzado'}[z] for z in vacias)}: sin eso no sé con qué te la pondrías.", parecidas=parecen)

    parte = _parte(armario, p, ESTACIONES)
    if parte is None:  # nada de su temporada con que llevarla
        return Veredicto("depende", "No tienes con qué llevarla", f"No veo en tu armario ropa de {' ni de '.join(p.temporadas)} para acompañarla.", parecidas=parecen)
    cada = _cada(parte) if parte else None
    pega, no_pega = [], []
    for z in (*otras, *(("capa",) if p.papel != "capa" else ())):
        if suyas := armario.a_la_vez(p, z):
            pega.append(ConQue(z, [m.id for m in suyas if armario.afinidad(p, m)], len(suyas)))
            no_pega += [Choque(m.id, choque(p, m)) for m in suyas if not armario.afinidad(p, m)]
    principal = pega[0]
    pega_poco = len(principal.pegan) * 2 < principal.total or any(not x.pegan for x in pega if x.papel != "capa")
    abre = armario.abre(p)
    datos = dict(cada=cada, abre=abre, pega=pega, no_pega=no_pega, parecidas=parecen, rescata=_rescata(con, armario, p, hoy), ejemplos=ejemplos(armario, p, _parejas_buenas(con), estacion(hoy)))

    motivos = []
    if vacias:
        motivos.append(f"Todavía no hay {' ni '.join(ZONA[z][1] for z in vacias)} en tu armario: cuento solo con lo demás.")
    suyas = [armario.abre(m) for m in armario.zonas[p.papel] if armario.cuenta(m)]
    if abre and p.papel != "capa":
        comparado = f" El número engaña: cada uno de tus {ZONA[p.papel][1]} da entre {min(suyas)} y {max(suyas)}." if len(suyas) > 1 and min(suyas) != max(suyas) else ""
        comparado = comparado.replace("cada uno de tus partes", "cada una de tus partes")
        motivos.append(f"Abre {abre} {'outfit' if abre == 1 else 'outfits'}.{comparado}")
    if p.papel != "capa" and (medias := [m for m in armario.a_la_vez(p, principal.papel) if armario.afinidad(p, m) == .5]) and len(medias) * 3 >= principal.total:
        motivos.append(f"Es bastante más {'arreglada' if p.formalidad > medias[0].formalidad else 'informal'} que {len(medias)} de tus {_tienes(armario, principal.papel)}: con esas pega a medias.")
    if (epocas := [e for e in ESTACIONES if vale(p, e)]) and len(epocas) < 3 and estacion(hoy) not in epocas:
        motivos.append(f"Cuento solo la ropa que has metido. Si te falta por añadir la de {' y '.join(epocas)}, esto cambiará.")
    if rescata := datos["rescata"]:
        motivos.append(f"Daría salida a {_nombres([mapa[i] for i in rescata])}, que ahora casi no {'tiene' if len(rescata) == 1 else 'tienen'} con qué ponerse.")
    if "tono" in faltan:
        motivos.append("No sé el color, así que no puedo decirte si pega ni si ya tienes algo igual.")
    datos["motivos"] = motivos

    reparto = _reparto(armario, p) if armario.zonas[p.papel] else f"no tienes {NADA[p.papel]}"
    frecuencia = f"Le tocaría salir {_de_cada(cada, _cuando(p))}" if cada else ""
    if iguales:
        cuantas = "una casi igual" if len(iguales) == 1 else f"{('dos', 'tres', 'cuatro')[len(iguales) - 2]} casi iguales"
        return Veredicto("no", "No te hace falta", f"Ya tienes {cuantas}: {_nombres(iguales)}.", **datos)
    if pega_poco or not cada:
        return Veredicto("no", "Le sacarías poco partido", f"Solo pega con {len(principal.pegan)} de tus {principal.total} {ZONA[principal.papel][principal.total != 1]}.", **datos)
    nueva = "" if del_tipo or "tipo" in faltan else f"no tienes {_plural(p.tipo)}"
    if p.papel == "capa" and del_tipo:
        return Veredicto("depende", "Solo si te encanta", f"Ya tienes {_nombres(del_tipo)}, que {'hace' if len(del_tipo) == 1 else 'hacen'} el mismo papel. {frecuencia}.", **datos)
    if parte >= SEMANA:
        parecida = next((mapa[x.id] for x in parecen), None) if p.tono_hex else None
        extra = f" Eso sí, mira antes {_nombres([parecida])}, que se parece." if parecida else ""
        return Veredicto("si", "En principio, sí" if faltan else "Sí, te vendría bien", f"{frecuencia}: {reparto}.{extra}", **datos)
    falta_zona = next((x.valor == "si" for x in si_fuera(armario) if x.papel == p.papel), False)
    if falta_zona and parte >= RARA_VEZ:
        return Veredicto("depende", "Te valdría, sin ser lo mejor", f"{frecuencia}: {reparto}, pero a otro le sacarías más partido.", **datos)
    if nueva or not parecen and parte >= RARA_VEZ:
        porque = f"Eso sí, {nueva}." if nueva else "Eso sí, no tienes nada parecido."
        return Veredicto("depende", "Solo si te encanta", f"{frecuencia}: {reparto}. {porque}", **datos)
    return Veredicto("no", "No te hace falta", f"{frecuencia}: {reparto}.", **datos)


def _rescata(con, armario: Armario, p: Prenda, hoy: date) -> list[int]:
    """Lo que hoy casi no tiene con qué ponerse, o lleva meses sin salir, y pega con ella."""
    if p.papel == "capa":
        return []
    otras = [m for z in OBLIGATORIOS if z != p.papel for m in armario.zonas[z] if armario.afinidad(p, m)]
    solas = [m for m in otras if len(armario.zonas[p.papel]) > 2 and sum(armario.afinidad(m, r) > 0 for r in armario.zonas[p.papel]) <= 1]
    apuntados = con.execute("SELECT COUNT(DISTINCT fecha) FROM outfits WHERE estado = 'puesto'").fetchone()[0]
    limite = (hoy - OLVIDO).isoformat()
    olvidadas = [m for m in otras if apuntados >= DIAS_PARA_OLVIDAR and m not in solas and de_temporada([m], hoy) and (m.ultimo_uso or "") < limite]
    return [m.id for m in (*solas, *olvidadas)][:4]


# --- Qué me falta ----------------------------------------------------------------

def _siguiente(epoca: str) -> str:
    todas = list(ESTACIONES)
    return todas[(todas.index(epoca) + 1) % 4]


def huecos(con, hoy: date) -> list[Hueco]:
    """Las compras que más se usarían, por orden: cada una cuenta con que ya se tiene la anterior."""
    armario = real = Armario(_mias(con))
    if not real.prendas:
        return []
    ahora = estacion(hoy)
    epocas = (ahora, _siguiente(ahora))  # lo que se compra es para ahora y para lo que viene
    pautas, parejas, puestas = estilos.listar(con), _parejas_buenas(con), Counter()
    # Con un pantalón negro en el armario nadie propone otro negro, aunque sea vaquero
    quedan = [b for b in basicos() if b.papel == "capa" or not any(_parentesco(b, m) >= .8 and _mismo_color(b, m) for m in real.zonas[b.papel])]
    r = []

    def gana(b: Prenda) -> float:
        partes = [(armario.toca(b, e) or 0) * (SE_REPITE if b.papel == "capa" else 1) for e in epocas]
        nueva = 1 - .7 * max((parecido(b, m) for m in armario.zonas[b.papel]), default=0) - .1 * any(m.tipo == b.tipo for m in armario.prendas)
        return sum(partes) / len(partes) * nueva * (1.1 if any(estilos.evaluar(b, x).nivel == "encaja" for x in pautas) else 1)

    while quedan and len(r) < MAX_HUECOS:
        quedan = [b for b in quedan if sum(h.prenda.papel == b.papel for h in r) < POR_ZONA]
        if not quedan:
            break
        b = max(quedan, key=gana)
        parte = _parte(armario, b, [e for e in epocas if vale(b, e)] or ESTACIONES)
        if not parte or parte < SEMANA:
            break
        r.append(_hueco(con, real, b, *_porque(real, b), _cada(parte), parejas, puestas, hoy))
        quedan.remove(b)
        armario = armario.con(b)
    return r


@dataclass
class QueFalta:
    huecos: list[Hueco]
    servido: list[SiFuera]  # las zonas donde otra más apenas saldría
    epocas: list[str]


def que_falta(con, hoy: date) -> QueFalta:
    ahora = estacion(hoy)
    return QueFalta(huecos(con, hoy), [x for x in si_fuera(Armario(_mias(con))) if x.valor == "no"], [ahora, _siguiente(ahora)])


def _hueco(con, armario: Armario, b: Prenda, zona: str, porque: str, cada: int | None, parejas: Counter, puestas: Counter, hoy: date) -> Hueco:
    deseadas = [d.id for d in prendas.buscar(con, estado="deseada", papel=b.papel) if _parentesco(b, d) >= .8 and parecido(b, d) > .6]
    return Hueco(b, zona, porque, cada, ejemplos(armario, b, parejas, estacion(hoy), puestas), deseadas, ideas.de(con, b.nombre), ideas.busqueda(con, b.nombre, hoy))


def _porque(real: Armario, b: Prenda) -> tuple[str, str]:
    """Por qué esa zona y por qué esa prenda."""
    if not real.zonas[b.papel]:
        return f"No tienes {NADA[b.papel]}.", ""
    reparto = _reparto(real, b)
    zona = f"{reparto[0].upper()}{reparto[1:]}."
    if not any(m.tipo == b.tipo for m in real.prendas):
        return zona, f"No tienes {_plural(b.tipo)}."
    cerca = max(real.zonas[b.papel], key=lambda m: parecido(b, m))
    return zona, f"Lo más parecido que tienes es {_nombres([cerca])}{f', {cerca.tono}' if cerca.tono else ''}."


# --- Estilos ---------------------------------------------------------------------

@dataclass
class DelArmario(Encaje):
    id: int = 0


@dataclass
class MiEstilo:
    pauta: Pauta
    tienes: list[DelArmario]
    falta: list[Hueco]


def mi_estilo(con, nombre: str, hoy: date) -> MiEstilo:
    """Qué tiene ya de ese estilo, por qué, y qué piezas de la pauta le faltan."""
    pauta = estilos.obtener(con, nombre)
    real = Armario(_mias(con))
    orden = {"encaja": 0, "a medias": 1, "no": 2}
    tienes = sorted((DelArmario(e.nivel, e.a_favor, e.en_contra, e.sin_saber, p.id) for p in colocadas(real.prendas) for e in [estilos.evaluar(p, pauta)]), key=lambda x: orden[x.nivel])
    ya = {p.tipo for p in real.prendas for x in tienes if x.id == p.id and x.nivel == "encaja"}
    parejas, puestas, falta = _parejas_buenas(con), Counter(), []
    for tipo in pauta.si.get("tipo", []):
        if tipo in ya:
            continue
        posibles = [b for b in basicos() if b.tipo == tipo and estilos.evaluar(b, pauta).nivel == "encaja"] or [_de_la_pauta(tipo, pauta)]
        if TIPOS[tipo] == "accesorio" or not real.prendas:
            falta.append((0, posibles[0]))
            continue
        b = max(posibles, key=lambda b: sum(real.toca(b, e) or 0 for e in ESTACIONES))  # la que sirva más épocas
        falta.append((_parte(real, b, ESTACIONES) or 0, b))
    falta.sort(key=lambda x: -x[0])
    return MiEstilo(pauta, tienes, [_hueco(con, real, b, "", _porque_estilo(real, b, parte), _cada(parte) or None, parejas, puestas, hoy) for parte, b in falta])


def _de_la_pauta(tipo: str, pauta: Pauta) -> Prenda:
    """Un ejemplo de algo que el usuario ha escrito en la pauta y no está en el catálogo."""
    primero = lambda campo, si_no=None: next(iter(pauta.si.get(campo, [])), si_no)
    tono = primero("tono", "negro")
    return _posible(-1000 - list(TIPOS).index(tipo), tipo, tono, nombre=f"{tipo.capitalize()} {tono}", tejido=primero("tejido"), corte=primero("corte"))


def _porque_estilo(real: Armario, b: Prenda, parte: float) -> str:
    suyas = [m for m in real.prendas if m.tipo == b.tipo]
    texto = f"Las que tienes no encajan: {_nombres(suyas[:2])}." if suyas else f"No tienes {_plural(b.tipo)}."
    if not parte:
        return texto
    if parte >= SEMANA:
        return f"{texto} Y te serviría a diario: {_reparto(real, b) if real.zonas[b.papel] else f'no tienes {NADA[b.papel]}'}."
    return f"{texto} Es por estilo, no por necesidad: le tocaría salir {_de_cada(_cada(parte))}."


# --- Deseadas --------------------------------------------------------------------

def deseadas(con, hoy: date) -> list[dict]:
    """La lista de deseos, con lo que pienso de cada una."""
    return [{"id": p.id, "valor": v.valor, "titulo": v.titulo} for p in prendas.buscar(con, estado="deseada") for v in [veredicto(con, p.id, hoy)]]


def desear(ctx: Contexto, prenda_id: int) -> Prenda:
    """La saca del alta normal: se completa igual, pero no es del usuario ni está en ninguna casa."""
    with transaccion(ctx.con):
        p = prendas.obtener(ctx.con, prenda_id)
        if p.estado == "activa":
            raise ValueError("Esa ya la tienes")
        prendas.anotar(ctx.con, prenda_id, {"casa": None, "origenes": {k: v for k, v in p.origenes.items() if k != "casa"}})
        return prendas.cambiar_estado(ctx.con, prenda_id, "deseada")


def desear_alta(ctx: Contexto, r: ResultadoAlta) -> ResultadoAlta:
    if r.prenda and r.prenda.estado == "borrador":
        r.prenda = desear(ctx, r.prenda.id)
    return r


def desear_idea(ctx: Contexto, idea_id: int) -> ResultadoAlta:
    i = ideas.obtener(ctx.con, idea_id)
    if i.enlace and (iguales := altas.con_enlace(ctx, i.enlace)):
        return next((altas.situacion(ctx.con, p.id) for p in iguales if p.estado == "deseada"), ResultadoAlta(None, "completa", iguales))
    if not i.foto_id:
        if not i.enlace:
            raise ValueError("De esta no tengo ni enlace ni foto. Haz una captura y súbela.")
        return desear_alta(ctx, altas.desde_texto(ctx, i.enlace))
    foto = fotos.obtener(ctx.con, i.foto_id)
    return desear_alta(ctx, altas.desde_producto(ctx, {"nombre": i.nombre, "marca": i.marca or i.tienda, "precio": i.precio, "enlace": i.enlace}, foto.clase, foto.ruta.read_bytes()))


def comprada(ctx: Contexto, prenda_id: int, hoy: date) -> Prenda:
    with transaccion(ctx.con):
        if prendas.obtener(ctx.con, prenda_id).estado != "deseada":
            raise ValueError("Esa prenda no está entre las deseadas")
        if not prendas.obtener(ctx.con, prenda_id).fecha_compra:
            prendas.actualizar(ctx.con, prenda_id, {"fecha_compra": hoy.isoformat()}, "usuario")
        p = prendas.cambiar_estado(ctx.con, prenda_id, "activa")
        altas.medir_las_demas(ctx, prenda_id)
    return p


def descartar(ctx: Contexto, prenda_id: int) -> Prenda:
    if prendas.obtener(ctx.con, prenda_id).estado not in ("deseada", "borrador"):
        raise ValueError("Esa prenda no está entre las deseadas")
    return prendas.cambiar_estado(ctx.con, prenda_id, "archivada")
