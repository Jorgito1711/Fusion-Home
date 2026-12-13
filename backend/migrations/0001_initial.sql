CREATE TABLE roles(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE permissions(id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL);
CREATE TABLE role_permissions(
  role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
  permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
  PRIMARY KEY(role_id, permission_id));
CREATE TABLE users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
  password_hash TEXT NOT NULL, role_id INTEGER NOT NULL REFERENCES roles(id),
  active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE rooms(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, icon TEXT NOT NULL DEFAULT 'door-closed',
  image TEXT, position INTEGER NOT NULL DEFAULT 0, is_demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE devices(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  type TEXT NOT NULL CHECK(type IN ('light','switch','plug','sensor','thermostat','blind','lock','other')),
  room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
  source TEXT NOT NULL CHECK(source IN ('demo','manual','homeassistant')),
  external_id TEXT, capabilities TEXT NOT NULL DEFAULT '{}',
  favourite INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0,
  UNIQUE(source, external_id));
CREATE TABLE demo_state(
  device_id INTEGER PRIMARY KEY REFERENCES devices(id) ON DELETE CASCADE, state TEXT NOT NULL);
CREATE TABLE cameras(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL,
  room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE RESTRICT,
  source TEXT NOT NULL CHECK(source IN ('manual','homeassistant')),
  external_id TEXT, credentials_enc BLOB, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE integrations(
  id INTEGER PRIMARY KEY, kind TEXT UNIQUE NOT NULL, url TEXT, token_enc BLOB,
  status TEXT NOT NULL DEFAULT 'disconnected', last_sync TEXT);
CREATE TABLE scenes(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, icon TEXT NOT NULL DEFAULT 'sparkles',
  description TEXT NOT NULL DEFAULT '', actions TEXT NOT NULL DEFAULT '[]',
  position INTEGER NOT NULL DEFAULT 0, is_demo INTEGER NOT NULL DEFAULT 0);
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO roles(name) VALUES('admin'),('member'),('guest');
INSERT INTO permissions(code) VALUES('devices.control'),('house.configure'),('integrations.manage'),('users.manage');
INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='admin';
INSERT INTO role_permissions SELECT r.id,p.id FROM roles r,permissions p WHERE r.name='member' AND p.code='devices.control';
