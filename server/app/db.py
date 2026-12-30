"""Conexión a SQLite. La carpeta de la base es también la de las fotos."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ESQUEMA = Path(__file__).with_name("esquema.sql")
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
        con.execute("PRAGMA user_version = 1")
    return con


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
