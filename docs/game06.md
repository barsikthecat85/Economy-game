# GAME-06 — browser MVP v0.6.0

Existing engine stays at version 0.5.0: no random-stream or coefficient changes. Web version is independent. FastAPI serves HTML/CSS/JS and same-origin JSON endpoints; no CDN, external fonts, paid API, build tool or external data service. Russian interface, responsive desktop/mobile, tables, SVG charts, real results from Session.submit and current state. Source observations and assumptions distinguished; no monthly execution report before the first turn. Sector names and data synthetic where underlying model is synthetic. Source links are informational.

## Run locally
Python 3.12:
    python -m venv .venv
    .venv/bin/pip install -r requirements-web.txt
    .venv/bin/python -m uvicorn economy.web:app --host 127.0.0.1 --port 8765
Open http://127.0.0.1:8765. Windows use .venv\\Scripts\\python.exe. No VPS deployment yet.

## API and storage
GET /api/games lists only campaigns owned by current browser. POST creates independent solo session (random seed by default; optional explicit seed for test/competition preparation). GET /api/games/{id} returns current computed state, latest ledger, chart series and journal. POST /api/games/{id}/decision takes turn and role-specific values, verifies ownership and active role, rejects stale submissions. DELETE removes owned campaign. Cookie is random 256-bit bearer, HttpOnly, SameSite Strict; owner hash stored server side; no future seeds exposed. No CORS, mutation custom header and cross-site check, CSP and no-store. All mutations serialized by single-process lock. Max 32 campaigns server-wide, 8 per browser, inactivity TTL 24h, cookie expiry 24h from last creation. No passwords, no personal data, no persistent storage, no recovery after restart; cookie clearing loses access. Browser users can run parallel independent games; not online shared co-op. Single worker only, not public production-ready. Set ECONOMY_SECURE_COOKIE=1 behind HTTPS; deploy only after GAME-07/08 auth, DB, transaction idempotency, rate limits, request size, resource monitoring and backup. No secret committed. Campaign names treated as text in DOM.

CI: unit tests, full 49-turn CLI, actual Chromium browser smoke for desktop and mobile, both roles, all views, real turn, reload, overflow and JS errors. No claim of manual visual review or load testing. Existing model remains limited as documented in GAME-01–05. 
