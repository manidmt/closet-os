"""Descargas hacia fuera. Nunca hacia la red local: en esta máquina hay otros servicios."""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

MAXIMO = 15 * 1024 * 1024


def _ips(host: str) -> list[str]:
    try:
        return [i[4][0] for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    except OSError as e:
        raise ValueError(f"No se encuentra {host}") from e


def _transporte():
    return None


def comprobar_publica(url: str) -> None:
    partes = urlsplit(url)
    if partes.scheme != "https" or not partes.hostname:
        raise ValueError("Solo se admiten enlaces https")
    try:
        ips = [str(ipaddress.ip_address(partes.hostname))]
    except ValueError:
        ips = _ips(partes.hostname)
    if not ips or not all(ipaddress.ip_address(ip).is_global for ip in ips):
        raise ValueError("Ese enlace apunta a la red local")


def _cliente() -> httpx.Client:
    return httpx.Client(transport=_transporte(), timeout=20)


def existe(url: str) -> bool:
    comprobar_publica(url)
    with _cliente() as c:
        r = c.head(url)
    return r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")


def descargar_imagen(url: str) -> bytes:
    with _cliente() as c:
        for _ in range(4):
            comprobar_publica(url)
            with c.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code != 200:
                    raise ValueError(f"La foto no se pudo descargar ({r.status_code})")
                contenido = bytearray()
                for trozo in r.iter_bytes():
                    contenido += trozo
                    if len(contenido) > MAXIMO:
                        raise ValueError("La foto es demasiado grande")
                return bytes(contenido)
    raise ValueError("Demasiadas redirecciones")
