"""Estilos: una pauta escrita que el usuario puede cambiar, y qué dice de cada prenda. No es una etiqueta puesta a ojo."""
import json
from dataclasses import dataclass, field
from typing import Literal

from .prendas import Prenda
from .tono import distancia
from .vocabulario import OPCIONES, TONOS

CAMPOS = {"tipo": list(OPCIONES["tipo"]), "tono": list(TONOS), "tejido": OPCIONES["tejido"], "corte": OPCIONES["corte"], "logo": OPCIONES["logo"]}
CERCA = 14  # un tono medido casi nunca cae justo en el de la pauta
Nivel = Literal["encaja", "a medias", "no"]


@dataclass
class Pauta:
    nombre: str
    texto: str = ""
    si: dict[str, list[str]] = field(default_factory=dict)
    no: dict[str, list[str]] = field(default_factory=dict)
    propuesta: bool = False  # la que viene puesta, sin que el usuario la haya tocado


@dataclass
class Encaje:
    nivel: Nivel
    a_favor: list[str]
    en_contra: list[str]
    sin_saber: list[str]


DE_PARTIDA = [Pauta(
    "Old money",
    "Ropa clásica y bien hecha que no llama la atención: neutros cálidos, azul marino, lana, algodón y ante, cortes limpios y ningún logo a la vista.",
    si={"tipo": ["camisa", "polo", "jersey", "cárdigan", "americana", "abrigo", "gabardina", "pantalón", "chino", "zapatos", "mocasines"],
        "tono": ["blanco óptico", "blanco roto", "crudo", "marfil", "hueso", "beige", "arena", "camel", "piedra", "topo", "tostado", "tabaco", "marrón", "marrón chocolate", "caqui claro",
                 "gris claro", "gris jaspeado", "gris medio", "gris marengo", "azul marino", "azul noche", "azul celeste", "verde botella", "verde salvia", "verde oliva", "burdeos"],
        "tejido": ["lana", "cachemira", "algodón", "lino", "seda", "punto", "pana", "franela", "sarga", "popelín", "ante", "cuero"],
        "corte": ["recto", "regular", "a medida"],
        "logo": ["ninguno"]},
    no={"tipo": ["sudadera", "pantalón de chándal", "camiseta de tirantes", "gorra"],
        "tono": ["turquesa", "fucsia", "naranja", "amarillo", "rojo", "azul royal"],
        "tejido": ["poliéster", "nailon", "técnico"],
        "corte": ["cargo", "parachute", "balloon", "oversize", "boxy", "cropped"],
        "logo": ["grande"]},
    propuesta=True)]


def _leer(f) -> Pauta:
    return Pauta(f["nombre"], f["texto"], **json.loads(f["reglas"]))


def listar(con) -> list[Pauta]:
    mias = [_leer(f) for f in con.execute("SELECT * FROM pautas ORDER BY rowid")]
    cambiadas = {p.nombre: p for p in mias}
    return [cambiadas.pop(p.nombre, p) for p in DE_PARTIDA] + list(cambiadas.values())


def obtener(con, nombre: str) -> Pauta:
    if p := next((p for p in listar(con) if p.nombre.lower() == nombre.lower()), None):
        return p
    raise LookupError(f"No hay ninguna pauta «{nombre}»")


def guardar(con, nombre: str, texto: str, si: dict, no: dict) -> Pauta:
    nombre = nombre.strip()
    if not nombre or "/" in nombre or len(nombre) > 40:
        raise ValueError("El estilo necesita un nombre corto y sin barras")
    for reglas in (si, no):
        for campo, valores in reglas.items():
            if campo not in CAMPOS:
                raise ValueError(f"{campo}: una pauta solo habla de {', '.join(CAMPOS)}")
            if malos := [v for v in valores if v not in CAMPOS[campo]]:
                raise ValueError(f"{campo}: «{malos[0]}» no vale")
    for campo in si:
        if dobles := set(si[campo]) & set(no.get(campo, [])):
            raise ValueError(f"{campo}: «{sorted(dobles)[0]}» no puede estar en las dos listas")
    ya = next((p.nombre for p in listar(con) if p.nombre.lower() == nombre.lower()), nombre)
    limpias = lambda r: {c: list(dict.fromkeys(r[c])) for c in CAMPOS if r.get(c)}
    con.execute("INSERT INTO pautas (nombre, texto, reglas) VALUES (?, ?, ?) ON CONFLICT(nombre) DO UPDATE SET texto = excluded.texto, reglas = excluded.reglas",
                (ya, texto.strip(), json.dumps({"si": limpias(si), "no": limpias(no)}, ensure_ascii=False)))
    return obtener(con, ya)


def borrar(con, nombre: str) -> None:
    """Quita la del usuario. Si venía puesta, vuelve la de partida."""
    con.execute("DELETE FROM pautas WHERE nombre = ?", (obtener(con, nombre).nombre,))


def _en(p: Prenda, campo: str, valores: list[str]) -> str | None:
    """Lo que cumple la prenda de esa lista, dicho en palabras."""
    valor = getattr(p, campo)
    if valor in valores:
        return {"ninguno": "sin logo", "discreto": "logo discreto", "grande": "logo grande"}[valor] if campo == "logo" else f"corte {valor}" if campo == "corte" else valor
    if campo == "tono" and p.tono_hex:
        # Solo entre verdes, entre azules...: un negro queda cerca de un azul noche, pero nadie diría que lo es
        hermanos = [t for t in valores if not valor or t.split()[0] == valor.split()[0]]
        cerca = min(hermanos, key=lambda t: distancia(p.tono_hex, TONOS[t]), default=None)
        if cerca and distancia(p.tono_hex, TONOS[cerca]) <= CERCA:
            return f"{valor}, casi {cerca}" if valor else cerca
    return None


def evaluar(p: Prenda, pauta: Pauta) -> Encaje:
    """Lo que falta por saber no cuenta en contra, pero tampoco a favor."""
    favor, contra, sin_saber = [], [], []
    for campo in CAMPOS:
        si, no = pauta.si.get(campo, []), pauta.no.get(campo, [])
        if not si and not no or campo == "corte" and p.papel in ("calzado", "accesorio"):
            continue
        if not getattr(p, campo) and not (campo == "tono" and p.tono_hex):
            sin_saber.append(campo)
        elif getattr(p, campo) not in si and (x := _en(p, campo, no)):  # lo que la pauta nombra manda sobre lo que se le acerca
            contra.append(x)
        elif x := _en(p, campo, si):
            favor.append(x)
    sabidos = sum(1 for c in CAMPOS if pauta.si.get(c) and c not in sin_saber and not (c == "corte" and p.papel in ("calzado", "accesorio")))
    if not contra and len(favor) * 2 > sabidos and len(favor) > 1:
        nivel: Nivel = "encaja"
    elif len(contra) < 2 and len(favor) > 2 * len(contra) or not contra:
        nivel = "a medias"
    else:
        nivel = "no"
    return Encaje(nivel, favor, contra, sin_saber)
