CREATE TABLE IF NOT EXISTS verification_sessions (
  state TEXT PRIMARY KEY,
  purpose TEXT NOT NULL,
  discord_user_id TEXT NOT NULL DEFAULT '',
  nonce TEXT NOT NULL DEFAULT '',
  expires_at INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_verification_sessions_expiry
  ON verification_sessions(expires_at);
