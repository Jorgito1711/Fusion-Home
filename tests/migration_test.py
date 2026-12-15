"""Simulates upgrading an existing Stage 2 database (migrations 0001+0002) to the current schema."""
import os, shutil, sys, tempfile
from pathlib import Path
t = Path(tempfile.mkdtemp())
os.environ["FUSION_DATA_DIR"], os.environ["FUSION_KEY_DIR"] = str(t / "data"), str(t / "keys")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import auth, db

full = db.MIGRATIONS
old = t / "old"; old.mkdir()
for f in ("0001_initial.sql", "0002_sessions.sql"):
    shutil.copy(full / f, old / f)
db.MIGRATIONS = old
db.migrate()
with db.session() as c:
    rid = c.execute("SELECT id FROM roles WHERE name='admin'").fetchone()[0]
    uid = c.execute("INSERT INTO users(username,display_name,password_hash,role_id) VALUES('jorge','Jorge',?,?)", (auth.hash_pw("clave-larga-123"), rid)).lastrowid
    c.execute("INSERT INTO sessions(user_id,token_hash,expires_at) VALUES(?,?,datetime('now','+5 days'))", (uid, "abc"))
    c.execute("INSERT INTO rooms(name) VALUES('Salón')")
    before = c.execute("SELECT password_hash FROM users").fetchone()[0]

db.MIGRATIONS = full
db.migrate()
with db.session() as c:
    u = c.execute("SELECT * FROM users").fetchone()
    assert u["password_hash"] == before and u["active"] == 1 and u["must_change_password"] == 0 and u["last_login_at"] is None
    assert c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1 and c.execute("SELECT name FROM rooms").fetchone()[0] == "Salón"
    perms = {r[0] for r in c.execute("SELECT p.code FROM role_permissions rp JOIN roles r ON r.id=rp.role_id JOIN permissions p ON p.id=rp.permission_id WHERE r.name='guest'")}
    assert perms == {"house.view"}, perms
    assert [r[0] for r in c.execute("SELECT version FROM schema_migrations ORDER BY 1")] == [1, 2, 3]
assert any(db.BACKUPS.glob("premigration-v2-*.db")), "falta la copia previa"
print("OK  la base de datos de la Etapa 2 se actualiza sin perder usuarios, sesiones ni datos, con copia previa")
