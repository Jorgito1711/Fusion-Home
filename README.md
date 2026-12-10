# FUSIÓN HOME
Stage 1: SQLite backend, migrations, persistent storage. The interface is unchanged.
A new install starts with an empty house; "Cargar la casa de demostración" adds clearly marked simulated data.
No real devices are connected and there is no login yet (Stage 2): keep port 8090 on your home network only
and do not publish it through the reverse proxy.

## Deploy on the Raspberry Pi
    docker compose up -d --build
Open http://<pi-address>:8090 (fonts and icons need internet access). Only this app's container is touched.

## Tests (any computer with Python)
    pip install -r requirements.txt -r requirements-dev.txt && python tests/smoke_test.py

See docs/BACKUP_ROLLBACK.md before updating.
