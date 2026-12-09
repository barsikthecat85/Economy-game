-- Isolated GAME-18 research database only. Never run against economy_game.
CREATE TABLE IF NOT EXISTS r18_meta (
  singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton),
  schema_version integer NOT NULL CHECK(schema_version=1)
);
INSERT INTO r18_meta(singleton,schema_version) VALUES(true,1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS r18_users (
  id text PRIMARY KEY, login text UNIQUE NOT NULL, password_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS r18_sessions (
  token_hash text PRIMARY KEY, user_id text NOT NULL REFERENCES r18_users(id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS r18_sessions_user ON r18_sessions(user_id);
CREATE TABLE IF NOT EXISTS r18_auth_limits (
  key text PRIMARY KEY, hits integer NOT NULL CHECK(hits>0), until_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS r18_campaigns (
  id text PRIMARY KEY, owner_id text NOT NULL REFERENCES r18_users(id),
  creation_key text NOT NULL, creation_hash text NOT NULL, name text NOT NULL,
  engine text NOT NULL, scenario text NOT NULL, seed bigint NOT NULL CHECK(seed>=0),
  revision integer NOT NULL DEFAULT 0 CHECK(revision BETWEEN 0 AND 1500),
  envelope text, accepted_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(owner_id,creation_key),
  CHECK((envelope IS NULL)=(accepted_at IS NULL)),
  CHECK(envelope IS NOT NULL OR revision=0),
  CHECK(envelope IS NULL OR octet_length(envelope)<=8388608)
);
CREATE TABLE IF NOT EXISTS r18_members (
  campaign_id text NOT NULL REFERENCES r18_campaigns(id) ON DELETE CASCADE,
  role text NOT NULL CHECK(role IN ('cb','fin')),
  user_id text NOT NULL REFERENCES r18_users(id),
  PRIMARY KEY(campaign_id,role), UNIQUE(campaign_id,user_id)
);
CREATE INDEX IF NOT EXISTS r18_members_user ON r18_members(user_id);
CREATE TABLE IF NOT EXISTS r18_receipts (
  campaign_id text NOT NULL, role text NOT NULL, request_key text NOT NULL,
  request_hash text NOT NULL, revision integer NOT NULL CHECK(revision BETWEEN 0 AND 1499),
  result_revision integer NOT NULL CHECK(result_revision BETWEEN 0 AND 1500),
  outcome text NOT NULL CHECK(outcome IN ('PENDING','COMMITTED')),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(campaign_id,role,request_key),
  UNIQUE(campaign_id,role,revision),
  FOREIGN KEY(campaign_id,role) REFERENCES r18_members(campaign_id,role) ON DELETE CASCADE,
  CHECK((outcome='PENDING' AND result_revision=revision) OR (outcome='COMMITTED' AND result_revision=revision+1))
);

-- GAME-18.3 extension; explicit isolated init only, no migration of old rows.
CREATE TABLE IF NOT EXISTS r18_lifecycle (
 campaign_id text PRIMARY KEY REFERENCES r18_campaigns(id) ON DELETE CASCADE,
 invite_status text NOT NULL CHECK(invite_status IN ('PENDING','ACCEPTED','DECLINED','CANCELLED')),
 invite_until timestamptz NOT NULL,
 decision_until timestamptz,
 renew_cb boolean NOT NULL DEFAULT false,
 renew_fin boolean NOT NULL DEFAULT false,
 CHECK((invite_status='ACCEPTED')=(decision_until IS NOT NULL))
);
CREATE TABLE IF NOT EXISTS r18_checkpoints (
 campaign_id text PRIMARY KEY REFERENCES r18_campaigns(id) ON DELETE CASCADE,
 revision integer NOT NULL CHECK(revision BETWEEN 1 AND 1500),
 packed bytea NOT NULL CHECK(octet_length(packed)<=16777216),
 created_at timestamptz NOT NULL DEFAULT now()
);

-- GAME-20 additive mode metadata; no previous campaign or save is rewritten.
CREATE TABLE IF NOT EXISTS r20_solo (
 campaign_id text PRIMARY KEY REFERENCES r18_campaigns(id) ON DELETE CASCADE,
 policy_version text NOT NULL CHECK(policy_version='released-policy-v1')
);
