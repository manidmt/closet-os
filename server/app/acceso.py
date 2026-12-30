"""Quién puede entrar: solo el usuario, con el token que firma Cloudflare Access. Ante la duda, no."""
from http.cookies import CookieError, SimpleCookie
from typing import Mapping

import jwt

from .config import Ajustes


class AccesoDenegado(Exception):
    def __init__(self, codigo: int, motivo: str):
        super().__init__(motivo)
        self.codigo, self.motivo = codigo, motivo


def claves(ajustes: Ajustes) -> jwt.PyJWKClient | None:
    return jwt.PyJWKClient(f"https://{ajustes.cf_dominio}/cdn-cgi/access/certs", cache_keys=True, lifespan=1800) if ajustes.cf_dominio else None


def _token(cabeceras: Mapping[str, str]) -> str:
    if token := (cabeceras.get("cf-access-jwt-assertion") or "").strip():
        return token
    try:
        galleta = SimpleCookie(cabeceras.get("cookie") or "").get("CF_Authorization")
    except CookieError:
        return ""
    return galleta.value.strip() if galleta else ""


def validar(cabeceras: Mapping[str, str], ajustes: Ajustes, claves) -> str:
    if not (ajustes.cf_dominio and ajustes.cf_aud and ajustes.emails and claves):
        raise AccesoDenegado(403, "El acceso no está configurado")
    token = _token(cabeceras)
    if not token:
        raise AccesoDenegado(401, "Hace falta iniciar sesión")
    try:
        datos = jwt.decode(token, claves.get_signing_key_from_jwt(token).key, algorithms=["RS256"], audience=ajustes.cf_aud,
                           issuer=f"https://{ajustes.cf_dominio}", options={"require": ["exp", "iss", "aud", "email"]})
    except Exception as e:
        raise AccesoDenegado(403, f"Sesión no válida ({type(e).__name__})") from e
    email = str(datos["email"]).strip().lower()
    if email not in ajustes.emails:
        raise AccesoDenegado(403, "Esta cuenta no tiene acceso")
    return email
