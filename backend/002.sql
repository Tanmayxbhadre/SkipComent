CREATE TABLE IF NOT EXISTS profiles(
 resource TEXT PRIMARY KEY REFERENCES resources, slug TEXT UNIQUE NOT NULL, tags TEXT NOT NULL,
 origin TEXT DEFAULT 'curated', logo TEXT, verified TEXT NOT NULL, first_discovery REAL);
CREATE TABLE IF NOT EXISTS events(
 visitor TEXT NOT NULL, resource TEXT REFERENCES resources, action TEXT, day INTEGER, at REAL,
 PRIMARY KEY(visitor,resource,action,day));
CREATE INDEX IF NOT EXISTS event_time ON events(at,resource);
CREATE TABLE IF NOT EXISTS reports(
 result TEXT REFERENCES results ON DELETE CASCADE, resource TEXT REFERENCES resources,
 visitor TEXT, reason TEXT, suggestion TEXT, at REAL, UNIQUE(result,resource,visitor));
CREATE TABLE IF NOT EXISTS usage(job TEXT REFERENCES jobs ON DELETE CASCADE,provider TEXT,units INTEGER,estimated_usd REAL);
CREATE TABLE IF NOT EXISTS owners(job TEXT PRIMARY KEY REFERENCES jobs ON DELETE CASCADE,visitor TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS visitor_jobs ON owners(visitor);
CREATE TABLE IF NOT EXISTS corrections(alias TEXT PRIMARY KEY,resource TEXT REFERENCES resources,reviewed TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS verifications(resource TEXT REFERENCES resources,url TEXT,checked REAL,status INTEGER,PRIMARY KEY(resource,url));
PRAGMA user_version=2;
