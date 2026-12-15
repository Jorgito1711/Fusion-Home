import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DATA = Path(os.getenv("FUSION_DATA_DIR", "/data"))
DB = DATA / "fusion.db"
BACKUPS = DATA / "backups"
MIGRATIONS = Path(__file__).parent / "migrations"


def connect():
    c = sqlite3.connect(DB, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c


@contextmanager
def session():
    c = connect()
    try:
        yield c
    finally:
        c.close()


@contextmanager
def tx(c):
    c.execute("BEGIN")
    try:
        yield
    except Exception:
        c.execute("ROLLBACK")
        raise
    c.execute("COMMIT")


def backup(tag):
    BACKUPS.mkdir(parents=True, exist_ok=True)
    dest = BACKUPS / f"{tag}-{datetime.now():%Y%m%d-%H%M%S}.db"
    src, dst = connect(), sqlite3.connect(dest)
    src.backup(dst)
    dst.close()
    src.close()
    return dest


def prune(tag, keep):
    for old in sorted(BACKUPS.glob(f"{tag}-*.db"))[:-keep]:
        old.unlink()


def migrate():
    """Apply pending migrations. A verified backup is made first; each file runs in one transaction."""
    DATA.mkdir(parents=True, exist_ok=True)
    c = connect()
    c.execute("CREATE TABLE IF NOT EXISTS schema_migrations("
              "version INTEGER PRIMARY KEY, name TEXT, applied_at TEXT DEFAULT CURRENT_TIMESTAMP)")
    done = {r[0] for r in c.execute("SELECT version FROM schema_migrations")}
    files = sorted(MIGRATIONS.glob("*.sql"))
    if done - {int(f.name[:4]) for f in files}:
        raise RuntimeError("La base de datos es más nueva que esta versión de la aplicación. "
                           "No se ha modificado nada. Actualiza el código o restaura una copia de seguridad.")
    pending = [f for f in files if int(f.name[:4]) not in done]
    if pending and done:
        backup(f"premigration-v{max(done)}")
    for f in pending:
        v = int(f.name[:4])
        try:
            c.executescript(f"BEGIN;\n{f.read_text()}\n"
                            f"INSERT INTO schema_migrations(version,name) VALUES({v},'{f.stem}');\nCOMMIT;")
        except Exception:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise
    c.close()


def audit(c, actor, action, target=None, detail=None):
    """Records who did what. Never pass passwords or tokens in `detail`."""
    c.execute("INSERT INTO audit_log(actor_id,action,target_id,detail) VALUES(?,?,?,?)",
              (actor, action, target, json.dumps(detail or {})))
