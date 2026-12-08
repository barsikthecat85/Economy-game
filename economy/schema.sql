CREATE TABLE IF NOT EXISTS eg_users (
 id text PRIMARY KEY, login text UNIQUE NOT NULL, password_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS eg_sessions (
 token_hash text PRIMARY KEY, user_id text NOT NULL REFERENCES eg_users(id) ON DELETE CASCADE,
 expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS eg_sessions_user ON eg_sessions(user_id);
CREATE TABLE IF NOT EXISTS eg_contests (
 id text PRIMARY KEY, owner_id text NOT NULL REFERENCES eg_users(id),
 name text NOT NULL, role text NOT NULL CHECK(role IN ('cb','fin')),
 seed bigint NOT NULL, engine text NOT NULL, invite_hash text UNIQUE NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS eg_games (
 id text PRIMARY KEY, owner_id text NOT NULL REFERENCES eg_users(id),
 name text NOT NULL, mode text NOT NULL CHECK(mode IN ('solo','cooperative','competition')),
 engine text NOT NULL, state jsonb NOT NULL, initial_state jsonb NOT NULL,
 turn integer NOT NULL CHECK(turn BETWEEN 0 AND 49),
 contest_id text REFERENCES eg_contests(id), invite_hash text UNIQUE,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(contest_id,owner_id)
);
CREATE TABLE IF NOT EXISTS eg_players (
 game_id text NOT NULL REFERENCES eg_games(id) ON DELETE CASCADE,
 role text NOT NULL CHECK(role IN ('cb','fin')), user_id text NOT NULL REFERENCES eg_users(id),
 PRIMARY KEY(game_id,role), UNIQUE(game_id,user_id)
);
CREATE INDEX IF NOT EXISTS eg_players_user ON eg_players(user_id);
CREATE TABLE IF NOT EXISTS eg_decisions (
 game_id text NOT NULL REFERENCES eg_games(id) ON DELETE CASCADE,
 turn integer NOT NULL CHECK(turn BETWEEN 0 AND 48),
 role text NOT NULL CHECK(role IN ('cb','fin')), payload jsonb NOT NULL,
 PRIMARY KEY(game_id,turn,role)
);
CREATE TABLE IF NOT EXISTS eg_turns (
 game_id text NOT NULL REFERENCES eg_games(id) ON DELETE CASCADE,
 turn integer NOT NULL CHECK(turn BETWEEN 1 AND 49), state jsonb NOT NULL,
 ledger jsonb NOT NULL, decisions jsonb NOT NULL, state_hash text NOT NULL,
 PRIMARY KEY(game_id,turn)
);
CREATE TABLE IF NOT EXISTS eg_auth_limits (
 key text PRIMARY KEY, hits integer NOT NULL, until_at timestamptz NOT NULL
);
