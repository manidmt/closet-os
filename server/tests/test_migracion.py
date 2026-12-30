import sqlite3

import pytest

from app.db import ESQUEMA, VERSION, conectar


def base_vieja(ruta):
    con = sqlite3.connect(ruta)
    con.executescript(ESQUEMA.read_text().replace(" AUTOINCREMENT", ""))
    con.executescript("""
        INSERT INTO casas VALUES ('Madrid', 0, 1);
        INSERT INTO prendas (id, nombre, casa) VALUES (3, 'Jersey', 'Madrid');
        INSERT INTO fotos (id, prenda_id, clase, procedencia, fichero, clave) VALUES (7, 3, 'plano', 'tienda', 'a.jpg', 'k');
        UPDATE prendas SET foto_id = 7;
        INSERT INTO outfits (id, fecha, estado, foto_id) VALUES (5, '2026-12-30', 'puesto', 7);
        INSERT INTO outfit_prendas VALUES (5, 3, 0);
        INSERT INTO detecciones (outfit_id, orden, vista) VALUES (5, 0, '{}');
        PRAGMA user_version = 1;""")
    con.close()


def test_migrar_conserva_todo_y_deja_de_reutilizar_numeros(tmp_path):
    base_vieja(tmp_path / "closet.db")
    con = conectar(tmp_path / "closet.db")
    assert con.execute("PRAGMA user_version").fetchone()[0] == VERSION
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1 and not con.execute("PRAGMA foreign_key_check").fetchall()
    assert con.execute("SELECT foto_id FROM prendas").fetchone()[0] == 7
    assert [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("fotos", "outfits", "outfit_prendas", "detecciones")] == [1, 1, 1, 1]
    indices = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {"fotos_prenda", "outfits_fecha"} <= indices
    con.execute("DELETE FROM outfits WHERE id = 5")  # y las relaciones siguen vivas
    assert con.execute("SELECT COUNT(*) FROM detecciones").fetchone()[0] == 0
    assert con.execute("INSERT INTO outfits (fecha, estado) VALUES ('2026-12-31', 'puesto')").lastrowid == 6


def test_abrir_dos_veces_no_vuelve_a_migrar(tmp_path):
    base_vieja(tmp_path / "closet.db")
    a, b = conectar(tmp_path / "closet.db"), conectar(tmp_path / "closet.db")
    assert b.execute("SELECT COUNT(*) FROM fotos").fetchone()[0] == a.execute("SELECT COUNT(*) FROM fotos").fetchone()[0] == 1


@pytest.mark.parametrize("version", [3, 4, 5, 6])
def test_las_tablas_nuevas_llegan_a_una_base_en_uso(tmp_path, version):
    """También a una que se abrió con la 5, que no llevaba todas."""
    con = conectar(tmp_path / "closet.db")
    con.execute("INSERT INTO prendas (id, nombre, casa) VALUES (3, 'Jersey', 'Madrid')")
    nuevas = {"casa_ciudades", "previsiones", "semana_propuestas", "viajes", "viaje_prendas", "looks", "pautas", "ideas"}
    for t in ("viaje_prendas", *sorted(nuevas - {"viaje_prendas"})):
        con.execute(f"DROP TABLE {t}")
    con.execute(f"PRAGMA user_version = {version}")
    con.close()
    con = conectar(tmp_path / "closet.db")
    assert nuevas <= {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert con.execute("PRAGMA user_version").fetchone()[0] == VERSION and con.execute("SELECT nombre FROM prendas").fetchone()[0] == "Jersey"
