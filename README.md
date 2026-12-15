# FUSIÓN HOME
Phase 3: family accounts (API and the Ajustes screen) on top of the Stage 2 login.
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

## Family accounts
In the app: Más → Ajustes → Mi cuenta (change password, sign out) and, for administrators, Usuarios (add, edit, role, deactivate, provisional password, close sessions, delete).
Admin-only routes: `GET/POST /api/users`, `PATCH /api/users/{id}`, `POST /api/users/{id}/password`,
`POST /api/users/{id}/sessions/revoke`, `POST /api/users/{id}/delete`, `GET /api/roles`, `GET /api/audit`.
Own password: `POST /api/auth/password`. Accounts created by an admin must choose their own password on first login.
Roles: admin (everything), member (view and control devices), guest (view only).
Try them at `/docs` while signed in as administrator.

## Tests (any computer with Python)
    pip install -r requirements.txt -r requirements-dev.txt && for t in smoke users migration; do python tests/${t}_test.py; done

See docs/BACKUP_ROLLBACK.md before updating.
