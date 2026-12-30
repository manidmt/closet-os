"""Zara: el servidor no le pide nada. Solo prepara el enlace para el navegador del usuario."""
from urllib.parse import quote


def enlace_busqueda(ref: str) -> str:
    return f"https://www.zara.com/es/es/search?searchTerm={quote(ref, safe='')}&section=MAN"
