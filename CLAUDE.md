# FUSIÓN HOME: permanent requirements
- UI in Spanish (Spain). Main target: TCL TAB 10, landscape; also phone, portrait, desktop.
- Calm, premium dark design. The approved Inicio screen must not be redesigned.
- No emoji icons, neon, or decorative controls. Mark sample data "Demostración".
- Never claim a real action succeeded when it did not. Confirm sensitive actions.
- Never expose tokens or Home Assistant credentials in the frontend.
- Never modify or stop existing NAS services, ports, mounts or files without approval.
- Deploy on port 8090. One section at a time, with approval before the next.

- Never delete or reset user data in a migration. New migrations are numbered SQL files, backup first.
- Secrets: encrypted with the key in /keys (separate volume). Never in the database, frontend or git.
- Demo devices (source="demo") are simulated; real control only for devices confirmed by Home Assistant.

- All /api routes except /api/status and /api/auth/* require a session; use `need(permission)`.

## Status
- Stage 1 (SQLite, migrations, backups, API): done. Stage 2 (login, one admin, roles/permissions): done, awaiting review.
- Next: Stage 3 configuration screens, 4 Dispositivos, 5 Home Assistant (explicit approval before installing), 6 cameras.
