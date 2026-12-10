import os
from pathlib import Path

from cryptography.fernet import Fernet

KEY = Path(os.getenv("FUSION_KEY_DIR", "/keys")) / "master.key"


def ensure(c):
    """Create the master key on first run; refuse to start if secrets exist but the key is gone."""
    if KEY.exists():
        return
    has = c.execute("SELECT 1 FROM integrations WHERE token_enc IS NOT NULL UNION "
                    "SELECT 1 FROM cameras WHERE credentials_enc IS NOT NULL").fetchone()
    if has:
        raise RuntimeError("Falta la clave maestra pero existen credenciales cifradas. "
                           "Restaura el volumen de claves antes de arrancar.")
    KEY.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(Fernet.generate_key())


def encrypt(text: str) -> bytes:
    return Fernet(KEY.read_bytes()).encrypt(text.encode())


def decrypt(blob: bytes) -> str:
    return Fernet(KEY.read_bytes()).decrypt(blob).decode()
