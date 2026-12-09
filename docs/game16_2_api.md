# GAME-16.2 — isolated cooperative research API and storage

Research only, not a deployment authorization. The production economy.server, economy.schema.sql, deployment scripts, existing 0.5.0 saves and VPS are untouched.

## Architecture and data boundaries

* Separate PostgreSQL database, explicitly named economy_research16 (or economy_research16_test for disposable tests), separate configuration ECONOMY_RESEARCH16_DSN. No fallback to ECONOMY_DATABASE_URL. Every transaction verifies actual database name, refuses legacy eg_* tables, and checks schema version 1. Only the explicit research init command creates r16_* tables. No automatic migration or startup DDL. A dedicated least-privilege DB role and isolation rehearsal are required before any external deployment.
* Reuses the existing transaction/semaphore/timeout infrastructure and scrypt/token helpers, not existing production users, sessions or data. Separate accounts and distinct cookie; random session tokens stored as hashes with expiration, logout revocation, per-login and global auth limits. Browser cookie is HttpOnly, SameSite=Strict, Secure for HTTPS; HTTP allowed only on loopback. Explicit origin and mutation header, JSON-only bounded bodies, duplicate-key rejection, no CORS, generic errors, no public API docs or raw save download.
* API prefix /api/v1. POST register, login, logout; GET me; GET/POST campaigns; POST campaigns/{id}/accept; GET campaigns/{id}; POST campaigns/{id}/decisions. Authentication and membership checked server-side; role derived from DB, never from a client move. Lobby created with a specified registered partner and fixed roles; only that partner accepts. No arbitrary join by guessing a campaign ID. Both accounts must exist. No anonymous or guest play.
* Campaign seed is generated on server. Store the GAME-16.1 private replay envelope in a text column to preserve canonical representation; store schema/engine/revision, membership, timestamps and immutable request receipts. Decisions, pending orders, published observations and state are reconstructed deterministically by the pinned engine; this is not yet a normalized reporting database.
* PostgreSQL SELECT FOR UPDATE locks the campaign before reading state, accepting an invitation or making a decision. A single transaction updates the envelope and inserts a receipt. First active player remains pending; second completes exactly one transition in canonical role order. Both roles' pending choices are never returned together. Scope views and available instruments by role; own decisions only. No seed, manifest, state checksum, private replay journal, latent events or future observations in player responses.
* Client UUIDv4 request ID per decision, unique by campaign and role, request body digest, unique revision/role receipt. Identical retry returns the original receipt even after the second player advanced the campaign. Different body with reused key, stale revision, or second key for same submitted revision rejected. Receipt is immutable (a first player's PENDING receipt remains PENDING; current state is fetched separately). Campaign creation is idempotent by owner/request ID. Partner acceptance is idempotent. No HTTP call advances the simulation on GET.
* Reconnect: after browser reload, re-login or server restart, list membership, open campaign and recover exact current revision and own pending move. Browser keeps its unacknowledged request ID/body in sessionStorage scoped by login/campaign and retries the same request after transport failure. Explicit logout clears local own request data. Network client is an isolated functional acceptance UI, not yet full GAME-15 terminal integration.

## Local disposable use only

From repo root, configure the separate already-created database and explicit loopback origin; use Python 3.12 and requirements-web.txt.

    export ECONOMY_RESEARCH16_DSN='postgresql://<local-research-role>:<local-password>@127.0.0.1:5432/economy_research16_test'
    export ECONOMY_RESEARCH16_ORIGIN='http://127.0.0.1:8797'
    python -m economy.storage16 --init
    python -m uvicorn economy.server16:factory --factory --host 127.0.0.1 --port 8797

Do not point at production or expose this server to the Internet. Open http://127.0.0.1:8797/ in two independent browser contexts, register both accounts, invite by login, accept, submit both roles, refresh/reopen. No external paid dependencies or API calls.

## CI

Separate PostgreSQL 17 service job, distinct credentials and database from legacy CI job. Tests check refusal of legacy database names and legacy tables, explicit origin, membership, invitations, concurrent independent DB connections, one committed turn, immutable receipts, role-private pending state, malformed requests, logout/re-login, and actual transaction rollback after injected failure between envelope UPDATE and receipt INSERT. Browser test exercises desktop/mobile, both roles, help, lost HTTP response, retry, process restart and reconnect. Existing production fingerprint and GAME-15 browser tests remain mandatory. No deployment steps.

## Remaining release gates

Replay cost grows with campaign length (the server currently reconstructs all history on each state read/mutation). Benchmark and design audited checkpoints or other bounded restore path before external deployment; resource limits, long-campaign load, lock timing, replay portability, separate runtime package for each immutable engine version, production-like backup/restore and rollback rehearsal. Dedicated DB role privileges and schema migration protocol still need release review. Add invitation rejection/expiry/abuse controls, deadline scheduler, reconnect/tournament policy, completed-campaign read-only behavior for both departed roles, and full GAME-15 network terminal integration. Current UI intentionally shows some public reports as expandable JSON, not the finished professional UI. No automatic progression for two departed offices via public API. Full 500-pair capitalization study and forecast/difficulty calibration remain open. No production go-ahead.
