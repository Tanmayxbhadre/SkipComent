CREATE TABLE IF NOT EXISTS shared_results(
 cache_key TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL,
 visual_text TEXT, visual_hash TEXT, color_hash TEXT,
 created REAL NOT NULL, expires REAL NOT NULL);
CREATE INDEX IF NOT EXISTS shared_visual ON shared_results(kind,visual_text,expires);
CREATE INDEX IF NOT EXISTS shared_expiry ON shared_results(expires);
CREATE TABLE IF NOT EXISTS shared_names(
 name TEXT NOT NULL, resource TEXT NOT NULL,
 cache_key TEXT NOT NULL REFERENCES shared_results(cache_key) ON DELETE CASCADE,
 PRIMARY KEY(name,resource,cache_key));
CREATE INDEX IF NOT EXISTS shared_name_lookup ON shared_names(name);
PRAGMA user_version=5;
