from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.acceso import AccesoDenegado, validar
from app.config import Ajustes

CLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTRA = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CLAVES = SimpleNamespace(get_signing_key_from_jwt=lambda t: SimpleNamespace(key=CLAVE.public_key()))


def ajustes(**k):
    base = dict(datos=None, automarcar=False, tapar_cara=True, sin_acceso=False, cf_dominio="equipo.cloudflareaccess.com", cf_aud="aud1", emails=frozenset({"yo@ejemplo.com"}))
    return Ajustes(**{**base, **k})


def firmar(clave=CLAVE, quitar=(), **cambios):
    datos = {"aud": ["aud1"], "iss": "https://equipo.cloudflareaccess.com", "email": "Yo@ejemplo.com", "exp": datetime.now(timezone.utc) + timedelta(hours=1), **cambios}
    return jwt.encode({k: v for k, v in datos.items() if k not in quitar}, clave, algorithm="RS256")


def test_token_bueno_por_cabecera_o_cookie():
    assert validar({"cf-access-jwt-assertion": firmar()}, ajustes(), CLAVES) == "yo@ejemplo.com"
    assert validar({"cookie": f"a=b; CF_Authorization={firmar()}"}, ajustes(), CLAVES) == "yo@ejemplo.com"


def test_sin_token_401():
    with pytest.raises(AccesoDenegado) as e:
        validar({}, ajustes(), CLAVES)
    assert e.value.codigo == 401


@pytest.mark.parametrize("token", [
    firmar(aud=["otra"]), firmar(iss="https://otro.cloudflareaccess.com"), firmar(email="otro@ejemplo.com"), firmar(exp=datetime.now(timezone.utc) - timedelta(minutes=5)),
    firmar(quitar=("exp",)), firmar(quitar=("email",)), firmar(clave=OTRA), "basura", jwt.encode({"email": "yo@ejemplo.com"}, "", algorithm="none")])
def test_token_malo_403(token):
    with pytest.raises(AccesoDenegado) as e:
        validar({"cf-access-jwt-assertion": token}, ajustes(), CLAVES)
    assert e.value.codigo == 403


@pytest.mark.parametrize("falta", [{"cf_aud": ""}, {"cf_dominio": ""}, {"emails": frozenset()}])
def test_sin_configurar_cierra(falta):
    with pytest.raises(AccesoDenegado) as e:
        validar({"cf-access-jwt-assertion": firmar()}, ajustes(**falta), CLAVES)
    assert e.value.codigo == 403
