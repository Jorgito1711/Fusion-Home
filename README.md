# FUSIÓN HOME
Stage 2: login (one administrator; users, roles and permissions are ready for family accounts).
A new install starts with an empty house; "Cargar la casa de demostración" adds clearly marked simulated data.
No real devices are connected. Keep port 8090 on your home network until HTTPS is set up.

## First start: create the administrator
1. `docker logs fusion-home` and copy the "código de configuración inicial" (new at every start, only shown while no user exists).
2. Open the app and create the account. Passwords are stored with bcrypt; sessions last 30 days.

## Forgot the password
    docker compose run --rm -it --no-deps web python -m backend.reset_password USERNAME
It changes only that password and closes its sessions; no data is touched.

## Deploy on the Raspberry Pi
    docker compose up -d --build
Open http://<pi-address>:8090 (fonts and icons need internet access). Only this app's container is touched.

## Tests (any computer with Python)
    pip install -r requirements.txt -r requirements-dev.txt && python tests/smoke_test.py

See docs/BACKUP_ROLLBACK.md before updating.
