"""Emergency password reset: docker compose run --rm --no-deps web python -m backend.reset_password USUARIO"""
import getpass
import sys

from . import auth, db


def main():
    if len(sys.argv) != 2:
        sys.exit("Uso: python -m backend.reset_password USUARIO")
    pw = getpass.getpass("Nueva contraseña: ")
    if pw != getpass.getpass("Repítela: "):
        sys.exit("No coinciden.")
    if auth.policy(pw):
        sys.exit(auth.policy(pw))
    name = sys.argv[1].strip().lower()
    with db.session() as c:
        n = c.execute("UPDATE users SET password_hash=? WHERE username=?", (auth.hash_pw(pw), name)).rowcount
        c.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)", (name,))
    print("Contraseña cambiada. Se han cerrado las sesiones abiertas." if n else "No existe ese usuario.")


main()
