"""Tiendas que rechazan al servidor: no se les pide nada, solo se prepara el enlace para el navegador del usuario."""
from urllib.parse import quote


def enlace_busqueda(ref: str, marca: str = "Zara") -> str:
    if marca != "Zara":
        return f"https://www.google.com/search?q={quote(f'{marca} {ref}', safe='')}"
    return f"https://www.zara.com/es/es/search?searchTerm={quote(ref, safe='')}&section=MAN"
