CREATE TABLE IF NOT EXISTS discovery_sources(
 id TEXT PRIMARY KEY, interval_seconds INTEGER NOT NULL, next_run REAL NOT NULL DEFAULT 0,
 lease_until REAL NOT NULL DEFAULT 0, lease_id TEXT, failures INTEGER NOT NULL DEFAULT 0, last_success REAL, error TEXT);
CREATE TABLE IF NOT EXISTS sync_runs(id INTEGER PRIMARY KEY,source TEXT,started REAL,finished REAL,status TEXT,accepted INTEGER,reviewed INTEGER,error TEXT);
CREATE INDEX IF NOT EXISTS sync_source ON sync_runs(source,started DESC);
CREATE TABLE IF NOT EXISTS discovery_records(
 id TEXT PRIMARY KEY, url TEXT UNIQUE NOT NULL, slug TEXT UNIQUE NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL,
 pricing TEXT, payload TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('verified','pending','review','broken','discontinued')),
 first_seen REAL NOT NULL, checked REAL NOT NULL);
CREATE INDEX IF NOT EXISTS discovery_category ON discovery_records(status,category,name);
CREATE TABLE IF NOT EXISTS source_evidence(resource TEXT NOT NULL, source TEXT NOT NULL, item TEXT NOT NULL, url TEXT NOT NULL,
 observed REAL NOT NULL, metric TEXT, value REAL, position INTEGER, PRIMARY KEY(source,item));
CREATE INDEX IF NOT EXISTS evidence_resource ON source_evidence(resource,source,observed);
CREATE TABLE IF NOT EXISTS metric_days(resource TEXT,source TEXT,day INTEGER,metric TEXT,value REAL, PRIMARY KEY(resource,source,day,metric));
CREATE TABLE IF NOT EXISTS discovery_review(source TEXT,item TEXT, payload TEXT, reason TEXT,updated REAL,PRIMARY KEY(source,item));
CREATE TABLE IF NOT EXISTS verification_history(resource TEXT,source TEXT,checked REAL,status TEXT, evidence TEXT, PRIMARY KEY(resource,source,checked));
CREATE VIRTUAL TABLE IF NOT EXISTS directory_fts USING fts5(id UNINDEXED,name,body,tokenize='unicode61 remove_diacritics 2');
PRAGMA user_version=3;
