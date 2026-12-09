# GAME-15 — local interactive headquarters

Launch from repository root with Python 3.12:

    python -m economy.headquarters15 --role cb
    python -m economy.headquarters15 --role fin --port 8796

Open http://127.0.0.1:8795/ or http://127.0.0.1:8796/. Separate in-memory campaigns, fixed server-side role, loopback only. No production routes, DB, accounts, saves, migrations, deployment or new external dependencies. Do not proxy this server to the Internet. This is the interactive offline-first candidate, not the production release. The other player office follows already-public advisor recommendations at meetings (CB) or once per month (Finance). Existing autonomous votes, budget consent, staffing and settlement constraints still apply. Multiplayer, authenticated role assignment and a shared cross-role campaign are GAME-16.

The existing AdvisorSession owns all economic transitions, calendar boundaries, daily crisis interruptions, votes, order validation, staff costs, settlement, forecasts and investigations. Three optional order slots per decision plus rate/extra fiscal package proposals. No client calculation of effects. CSRF token and monotonically increasing form revision; atomic local copy on submit. No arbitrary fast-forward; one engine step, which can stop at an earlier deadline. Role authorization is server-side; stale forms rejected.

Dashboard: weekly brief, calendar of known meetings, queued operations and routine release dates, news and follow-ups, public market tape and capitalization/GDP, primary offerings and investor holdings, social segments, bank and company reports, fiscal stocks, facilities/FX, advisors, crisis/agents and searchable decision journal. Sector financial data and household real-income/unemployment are explicitly synthetic presentation reports released with the aggregate bank report; fiscal stock snapshot released with budget. Until then display unavailable, not raw current state. Do not treat this convention as an actual Russian reporting schedule. Calendar never lists unpublished event results. The engine is not serialized to the browser. Forecast ranges are heuristic; counterfactuals are retrospective conditional comparisons, not causal estimates. No future event effects, private causes, agent decision coefficients, random seed or pending counterfactuals displayed.

Use a consistent color/dash chart legend and focusable observations; each series is rebased to 100 for relative chart display, raw quote in the point label. No false shared raw unit. Dated public event overlays do not assert causal effects. Separate published capitalization/GDP chart includes the 66% target. Keyboard/tap context help; tables scroll independently on small displays. Unit and browser tests in CI (both roles, desktop and narrow mobile widths, actual submission, help and role checks).

Limits: no auth/persistence/multiplayer in this local prototype; role-specific controls but public economic dashboards shared in design. Some non-core fields retain technical labels and generic help; formal usability and disclosure audit required before release. Corporate groups, bank groups and portfolios remain synthetic. Full financial statements, daily budget/revenue settlement, secondary debt trades, individual bank resolution and comprehensive investor balance sheets not implemented. No artificial target achievement or changes to the legacy production engine.

See docs/game16_release_plan.md for release gates.
