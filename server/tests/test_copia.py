import subprocess
import sys
from pathlib import Path

import pytest

from app import db, fotos, prendas

COPIA = Path(__file__).resolve().parents[2] / "despliegue" / "copia.py"


def copiar(datos, destino, fecha="2026-12-30", *extra):
    return subprocess.run([sys.executable, str(COPIA), str(datos), str(destino), "--fecha", fecha, *extra], capture_output=True, text=True)


@pytest.fixture
def datos(con, jpg):
    p = prendas.crear(con, {"nombre": "Balloon"}, "usuario")
    fotos.guardar(con, jpg, "plano", "mia", p.id)
    return db.carpeta(con)


def test_copia_se_puede_restaurar(datos, tmp_path):
    r = copiar(datos, tmp_path / "copia")          # con la base abierta y en WAL
    assert r.returncode == 0, r.stderr
    restaurada = tmp_path / "restaurada"
    restaurada.mkdir()
    (tmp_path / "copia" / "closet-2026-12-30.db").rename(restaurada / "closet.db")
    (tmp_path / "copia" / "fotos").rename(restaurada / "fotos")
    c = db.conectar(restaurada / "closet.db")
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    p = prendas.buscar(c, estado=None)[0]
    assert p.nombre == "Balloon" and fotos.de_prenda(c, p.id)[0].ruta.exists()
    c.close()


def test_disco_sin_montar_falla_y_no_escribe(datos, tmp_path):
    destino = tmp_path / "disco" / "closet-os"
    r = copiar(datos, destino, "2026-12-30", "--montaje", str(tmp_path / "disco"))
    assert r.returncode == 1 and "montado" in r.stderr and not destino.exists()


def test_guarda_14_copias_de_la_base(datos, tmp_path):
    for dia in range(1, 17):
        assert copiar(datos, tmp_path / "copia", f"2026-12-{dia:02}").returncode == 0
    bases = sorted(p.name for p in (tmp_path / "copia").glob("closet-*.db"))
    assert len(bases) == 14 and bases[0] == "closet-2026-12-03.db" and bases[-1] == "closet-2026-12-16.db"


def test_no_borra_fotos_de_la_copia_aunque_falten_en_el_original(datos, tmp_path):
    copiar(datos, tmp_path / "copia")
    for f in (datos / "fotos").iterdir():
        f.unlink()
    copiar(datos, tmp_path / "copia", "2026-12-31")
    assert len(list((tmp_path / "copia" / "fotos").iterdir())) == 1


def test_sin_base_falla(tmp_path):
    (tmp_path / "vacia").mkdir()
    assert copiar(tmp_path / "vacia", tmp_path / "copia").returncode == 1
