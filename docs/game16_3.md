# GAME-16.3 — research checkpoints, network terminal and deadlines

No production rollout, DB access, migration or modification of existing production saves. This is a separate research branch and disposable CI database. The accepted GAME-14 economic engine and source manifest remain unchanged.

## Checkpoints

The GAME-16.1 private replay envelope remains authoritative. Every eight committed turns (never a pending move), store the latest private checkpoint in r16_checkpoints in the same SQL transaction as the journal/receipt. Compress bounded JSON with zlib; no pickle or executable code from client data. Decode only dataclasses defined in fixed, manifest-listed engine modules. Preserve dictionary insertion order, tuple/set/date and dataclass types. Verify engine/version, source manifest, journal prefix hash, ordered snapshot hash, canonical state checksum and date anchor. Replay remaining turns, verify every suffix checksum and final state, then reconstruct any pending decision. A damaged/unsupported checkpoint falls back to full authoritative replay, not an unchecked state. Checkpoints never leave the server. Trusted server storage is assumed; hashes are integrity checks, not signatures against a privileged DB attacker.

The latest checkpoint is sufficient for a maximum of seven suffix transitions when snapshots are successfully written. This bounds replay count, not total time or memory: validation, compressed snapshot size and full state checks still grow with the campaign. Fallback can be expensive. No public checkpoint uploads, arbitrary classes or dynamic code execution. No old engine or data edits.

## Invitation and deadlines

Fixed invitation expires after 48 real hours. Only invited partner may decline/accept; only owner may cancel a pending invitation. Declined, cancelled and expired invitations no longer occupy the active quota. No action on accepted campaigns by these endpoints. New decision deadline: 24 hours for normal play, two hours for crisis, based on PostgreSQL clock after row lock; reset only on a committed turn. An expired deadline rejects new decisions but preserves already committed/pending moves and prior idempotency receipts. No automatic policy or economic transition. Both role holders must consent to renewal referencing the exact revision and deadline. First consent remains pending, second renews the deadline without advancing the simulation. Stale consent rejected. No background scheduler; all expiry checks are request-driven.

Two additive research tables are created by explicit research init only. Existing research rows without lifecycle metadata need an explicit migration design and approval before any non-disposable use. No automatic backfill, production schema change, new external service or paid dependency.

## Network terminal

Existing GAME-15 renderer reused with authenticated /api/v1/campaigns/{id}/terminal route, external JS/CSS and existing eleven panels. Network form submits to versioned decisions API, not local /turn. Four order slots, fiscal fields, role-specific help and target validation. Pending decision disables further moves, deadline state and renewal consent are visible, own history only; old local mode remains intact. Session-scoped unacknowledged request kept for same-ID retry after response loss. Server renders only authorized public and role-scoped reports; never sends raw save, latent effects, seed, private comparison or other player's pending move. Lobby remains as a functional lightweight interface. Network refresh is explicit, no WebSocket or polling required. Full formal disclosure/UX audit remains a release gate.

## CI / limitations

Tests: checkpoint roundtrip and suffix count, pending restoration, corruption fallback, class allowlist, order preservation, actual DB snapshot transaction/fallback, invitation rules and deadline mutual consent. Dedicated Playwright: two accounts, desktop/mobile, all terminal sections, role help, actual two-party move, market series toggles, deadline renewal and unchanged revision. Load benchmark on 131-turn credit-crisis fixture, compare full and checkpoint replay, verify exact state and suffix count, 12 concurrent DB reads via three workers. Report measured medians and max, not hardcoded speed claims. Full legacy fingerprint, browser tests and scenario suites remain mandatory.

Remaining: 500 paired full-campaign balance study and forecast calibration, long-campaign cross-runtime restore, full capacity/peak memory and fault-injection assessment on deployment-equivalent hardware, tournament rules, invitation abuse controls and migration rehearsal, runtime package retention for each version, backup/restore and rollback rehearsal. No production go-ahead.
