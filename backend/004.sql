CREATE TABLE IF NOT EXISTS personalization(owner TEXT PRIMARY KEY, preferences TEXT NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS interactions(owner TEXT NOT NULL, resource TEXT NOT NULL, action TEXT NOT NULL, bucket INTEGER NOT NULL, at REAL NOT NULL, PRIMARY KEY(owner,resource,action,bucket));
CREATE INDEX IF NOT EXISTS interaction_owner ON interactions(owner,at);
CREATE TABLE IF NOT EXISTS rec_feedback(owner TEXT NOT NULL, resource TEXT NOT NULL, choice TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(owner,resource));
CREATE TABLE IF NOT EXISTS shared_collections(token TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL, resources TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS shared_owner ON shared_collections(owner);
PRAGMA user_version=4;
