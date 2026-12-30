"""Conexión a SQLite. La carpeta de la base es también la de las fotos."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ESQUEMA = Path(__file__).with_name("esquema.sql")
VERSION = 6
CASAS = ("Pueblo", "Playa", "Madrid")


def conectar(ruta: Path) -> sqlite3.Connection:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, timeout=5, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 5000")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA foreign_keys = ON")
    if con.execute("PRAGMA user_version").fetchone()[0] == 0:
        con.executescript(ESQUEMA.read_text())
        with transaccion(con):
            if not con.execute("SELECT 1 FROM casas").fetchone():
                con.executemany("INSERT INTO casas VALUES (?, ?, ?)", [(c, i, c == "Madrid") for i, c in enumerate(CASAS)])
        con.execute(f"PRAGMA user_version = {VERSION}")
    if con.execute("PRAGMA user_version").fetchone()[0] == 1:
        _sin_reutilizar_numeros(con)
    if con.execute("PRAGMA user_version").fetchone()[0] == 2:
        _tono_por_foto(con)
    if con.execute("PRAGMA user_version").fetchone()[0] in (3, 4, 5):
        con.executescript(ESQUEMA.read_text())  # de la 4 a la 6 solo se añaden tablas
        con.execute(f"PRAGMA user_version = {VERSION}")
    return con


def _sin_reutilizar_numeros(con: sqlite3.Connection) -> None:
    """Versión 2: rehace fotos y outfits con AUTOINCREMENT, que SQLite no deja añadir a una tabla ya hecha."""
    con.execute("PRAGMA foreign_keys = OFF")
    try:
        with transaccion(con):
            if con.execute("PRAGMA user_version").fetchone()[0] != 1:  # la web y el trabajador arrancan a la vez
                return
            for tabla in ("fotos", "outfits"):
                creacion = con.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (tabla,)).fetchone()["sql"]
                indices = [f["sql"] for f in con.execute("SELECT sql FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NOT NULL", (tabla,))]
                con.execute(creacion.replace(tabla, f"{tabla}_nueva", 1).replace("INTEGER PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT", 1))
                con.execute(f"INSERT INTO {tabla}_nueva SELECT * FROM {tabla}")
                con.execute(f"DROP TABLE {tabla}")
                con.execute(f"ALTER TABLE {tabla}_nueva RENAME TO {tabla}")
                for sql in indices:
                    con.execute(sql)
            if con.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("La migración dejaría datos sueltos; no se ha cambiado nada")
            con.execute("PRAGMA user_version = 2")
    finally:
        con.execute("PRAGMA foreign_keys = ON")


def _tono_por_foto(con: sqlite3.Connection) -> None:
    """Versión 3: cada foto guarda el color que se ha medido en ella."""
    with transaccion(con):
        hay = {f["name"] for f in con.execute("PRAGMA table_info(fotos)")}
        for columna in {"tono_hex", "visto"} - hay:
            con.execute(f"ALTER TABLE fotos ADD COLUMN {columna} TEXT")
        con.execute("PRAGMA user_version = 3")


@contextmanager
def transaccion(con: sqlite3.Connection):
    """Transacción inmediata; si ya hay una abierta, se une a ella."""
    if con.in_transaction:
        yield con
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        yield con
    except BaseException:
        con.execute("ROLLBACK")
        raise
    con.execute("COMMIT")


def carpeta(con: sqlite3.Connection) -> Path:
    return Path(con.execute("PRAGMA database_list").fetchone()["file"]).parent
