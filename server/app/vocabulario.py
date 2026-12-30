"""Vocabulario único: de aquí salen los prompts, la validación y los formularios."""
import json
import unicodedata
from pathlib import Path

DATOS: dict = json.loads(Path(__file__).with_name("vocabulario.json").read_text())
TIPOS: dict[str, str] = DATOS["tipos"]  # tipo -> papel
AJENOS: dict[str, str] = DATOS["tipos_ajenos"]  # lo que puede llevar otra persona en una foto y no es para dar de alta
PAPELES: list[str] = DATOS["papeles"]
TONOS: dict[str, str] = DATOS["tonos"]
OPCIONES: dict[str, list[str]] = {
    "tipo": list(TIPOS), "papel": PAPELES, "corte": DATOS["cortes"], "tejido": DATOS["tejidos"], "logo": DATOS["logos"],
    "grosor": DATOS["grosores"], "largo": DATOS["largos"], "temporadas": DATOS["temporadas"],
}


def normal(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar."""
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn").strip()
