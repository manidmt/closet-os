#!/usr/bin/env python3
"""Copia de seguridad de la base y las fotos.

Uso: copia.py <carpeta de datos> <destino> [--montaje <disco>] [--fecha AAAA-MM-DD]
Con --montaje, falla si ese disco no está montado, para no llenar el principal sin querer.
"""
import argparse
import os
import shutil
import sqlite3
import sys
from datetime import date
from pathlib import Path

CONSERVAR = 14


def copiar(datos: Path, destino: Path, fecha: str, montaje: Path | None) -> None:
    if montaje and not os.path.ismount(montaje):
        raise RuntimeError(f"{montaje} no está montado")
    if not (datos / "closet.db").exists():
        raise RuntimeError(f"No hay base de datos en {datos}")
    (destino / "fotos").mkdir(parents=True, exist_ok=True)
    os.chmod(destino, 0o700)
    provisional = destino / "closet.tmp"
    provisional.unlink(missing_ok=True)
    origen, copia = sqlite3.connect(datos / "closet.db"), sqlite3.connect(provisional)
    try:
        origen.backup(copia)
        if copia.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("La copia de la base no ha salido bien")
    finally:
        origen.close()
        copia.close()
    provisional.replace(destino / f"closet-{fecha}.db")
    # Los nombres de las fotos son su huella: si ya está, es la misma
    for foto in (datos / "fotos").glob("*"):
        if foto.suffix != ".tmp" and not (destino / "fotos" / foto.name).exists():
            medias = destino / "fotos" / (foto.name + ".tmp")
            shutil.copy2(foto, medias)
            medias.replace(destino / "fotos" / foto.name)
    for vieja in sorted(destino.glob("closet-*.db"))[:-CONSERVAR]:
        vieja.unlink()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("datos", type=Path)
    p.add_argument("destino", type=Path)
    p.add_argument("--montaje", type=Path)
    p.add_argument("--fecha", default=date.today().isoformat())
    a = p.parse_args()
    try:
        copiar(a.datos, a.destino, a.fecha, a.montaje)
    except (RuntimeError, OSError, sqlite3.Error) as e:
        sys.exit(f"Copia fallida: {e}")
