CREATE TABLE IF NOT EXISTS pastes (
  id TEXT PRIMARY KEY,
  content BLOB NOT NULL,
  title TEXT NULL,
  syntax TEXT DEFAULT 'plain',
  created_at INT NOT NULL,
  expires_at INT NULL,
  burn_after_read INT DEFAULT 0,
  deleted INT DEFAULT 0,
  updated_at INT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pastes_exp ON pastes(expires_at);
CREATE INDEX IF NOT EXISTS idx_pastes_flags ON pastes(deleted, burn_after_read);
