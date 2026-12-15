ALTER TABLE users ADD COLUMN last_login_at TEXT;
ALTER TABLE users ADD COLUMN updated_at TEXT;
ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0;
CREATE INDEX sessions_user ON sessions(user_id);
CREATE TABLE audit_log(
  id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  actor_id INTEGER, action TEXT NOT NULL, target_id INTEGER, detail TEXT NOT NULL DEFAULT '{}');
INSERT INTO permissions(code) VALUES('house.view');
INSERT INTO role_permissions SELECT r.id, p.id FROM roles r, permissions p WHERE p.code='house.view';
