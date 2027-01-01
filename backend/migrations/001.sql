CREATE TABLE account (
 uid TEXT PRIMARY KEY, credential TEXT NOT NULL,
 platform INTEGER NOT NULL DEFAULT 0 CHECK(platform IN (0,1))
);
CREATE TABLE tenant (
 tenant_id TEXT PRIMARY KEY, active INTEGER NOT NULL CHECK(active IN (0,1)),
 quota INTEGER NOT NULL CHECK(quota>=0), used INTEGER NOT NULL DEFAULT 0 CHECK(used>=0)
);
CREATE TABLE membership (
 tenant_id TEXT REFERENCES tenant, uid TEXT REFERENCES account,
 role TEXT NOT NULL CHECK(role IN ('admin','maintainer','employee')),
 active INTEGER NOT NULL CHECK(active IN (0,1)), PRIMARY KEY(tenant_id,uid)
);
CREATE TABLE department (
 tenant_id TEXT REFERENCES tenant, dept TEXT, PRIMARY KEY(tenant_id,dept)
);
CREATE TABLE knowledge_base (
 tenant_id TEXT REFERENCES tenant, kb TEXT, PRIMARY KEY(tenant_id,kb)
);
CREATE TABLE affiliation (
 tenant_id TEXT, uid TEXT, dept TEXT, PRIMARY KEY(tenant_id,uid,dept),
 FOREIGN KEY(tenant_id,uid) REFERENCES membership,
 FOREIGN KEY(tenant_id,dept) REFERENCES department
);
CREATE TABLE kb_grant (
 tenant_id TEXT, kb TEXT, dept TEXT, access_mode TEXT NOT NULL CHECK(access_mode IN ('read','write')),
 PRIMARY KEY(tenant_id,kb,dept),
 FOREIGN KEY(tenant_id,kb) REFERENCES knowledge_base,
 FOREIGN KEY(tenant_id,dept) REFERENCES department
);
CREATE TABLE login_session (
 digest TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES account,
 tenant_id TEXT, expires BIGINT NOT NULL,
 FOREIGN KEY(tenant_id,uid) REFERENCES membership
);
