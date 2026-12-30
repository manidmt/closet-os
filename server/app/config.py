"""Ajustes de la aplicación, leídos de variables CLOSET_* o del fichero .env del repositorio."""
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Ajustes:
    datos: Path
    automarcar: bool
    tapar_cara: bool
    sin_acceso: bool
    cf_dominio: str
    cf_aud: str
    emails: frozenset[str]

    @property
    def base(self) -> Path:
        return self.datos / "closet.db"


def _leer_env(ruta: Path) -> dict[str, str]:
    if not ruta.exists():
        return {}
    pares = (l.split("=", 1) for l in ruta.read_text().splitlines() if "=" in l and not l.lstrip().startswith("#"))
    return {k.strip(): v.strip().strip("\"'") for k, v in pares}


def _entorno() -> dict[str, str]:
    return {**_leer_env(RAIZ / ".env"), **os.environ}


def casas() -> list[str]:
    """Con las que empieza una base nueva. La primera es donde se está."""
    return [c.strip() for c in _entorno().get("CLOSET_CASAS", "").split(",") if c.strip()] or ["Casa"]


def cargar() -> Ajustes:
    env = _entorno()

    def si(clave: str, defecto: str) -> bool:
        return env.get(clave, defecto).strip().lower() in {"1", "true", "si", "sí"}

    return Ajustes(
        datos=Path(env.get("CLOSET_DATOS", RAIZ / "data")).expanduser(),
        automarcar=si("CLOSET_AUTOMARCAR", "0"),
        tapar_cara=si("CLOSET_TAPAR_CARA", "1"),
        sin_acceso=si("CLOSET_SIN_ACCESO", "0"),
        cf_dominio=env.get("CLOSET_CF_DOMINIO", "").removeprefix("https://").rstrip("/"),
        cf_aud=env.get("CLOSET_CF_AUD", ""),
        emails=frozenset(e.strip().lower() for e in env.get("CLOSET_EMAILS", "").split(",") if e.strip()),
    )
