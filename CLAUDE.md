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

- Permissions are checked in the backend on every request; roles are fixed (admin, member, guest).
- Nobody can change their own role, deactivate or delete themselves; at least one active admin must remain.
- Role change, deactivation, deletion and password reset revoke that user's sessions. Audit log never stores secrets.

- Design language (frontend/style.css): warm graphite background, dark glass panels (blur only on nav, top bar, menus, dialogs),
  per-function muted accents (amber lights, green security, lilac music, cyan climate, blue active). Icon-only rail with aria-labels.
- Never rename the ids / data-* attributes used by the JavaScript. No decorative controls without a function.

## Status
- Stages 1-2, Phase 3 (family accounts) done. Visual redesign applied (awaiting review on the real tablet).
- Pending: self-host Inter and Lucide icons (no CDN), then house configuration screens, Dispositivos, Home Assistant, cameras.
