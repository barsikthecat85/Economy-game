# GAME-16.1 — research saves, deterministic barrier and capitalization accounting

Status: isolated research implementation, not a production migration. Based on accepted GAME-14 main f3f4688076693f12adf710d40fe01f01f7cc32f9 while GAME-15 PR is tested separately. The production server, schema, existing loader and legacy 0.5.0 campaigns are untouched.

## Save format

* Registry distinguishes production 0.5.0 (existing database loader only) from research 0.11.0-advisors-research (new replay adapter).
* Schema 1 private envelope: engine identifier, pinned source revision, manifest SHA-256, RNG contract, seed, scenario, immutable two-role identities, revision, accepted decision journal, pending submission, state SHA-256.
* The 37-entry pinned Git blob manifest covers the research engine's dependencies and baseline data. New source or data under the same engine identifier is rejected rather than silently reinterpreted. A future release needs a new adapter/version and retained runnable old engine. This is not yet a multi-version runtime packaging solution.
* Explicit JSON only. No pickle, arbitrary class loading or raw object deserialization. Duplicate keys, nonfinite values, invalid role/schema, unknown version, oversize envelope, mismatched digest and replay divergence rejected.
* Replay constructs the same engine and applies accepted CB then Finance decisions in canonical order, verifying dates and a deterministic checksum of the complete private dataclass state at every transition. Partial pending submission survives round-trip.
* SHA-256 is corruption detection, not a signature/authentication mechanism. Keep private envelopes in trusted server storage; do not make downloads or accept arbitrary external save uploads. Seed, latent events, private journal, source manifest and internal coefficients must never enter a player payload.
* Replay is CPU-intensive late in the campaign. Checkpointing with audited serialization, resource profiling, cross-platform/Python runtime reproducibility, independent golden fixtures and authenticated storage are mandatory before release. Current tests establish deterministic comparisons on the CI runtime, not portability.

## Cooperative barrier

Fixed distinct players in each role. Caller supplies an already authenticated identity; authentication itself is not implemented. Both moves reference the same committed revision; first submission remains pending without advancing the calendar. Duplicate identical pending submission returns PENDING; changed pending or stale revision rejected. When both active roles have submitted, a single detached candidate is validated by the existing engine and committed atomically in process; canonical role order eliminates arrival-order dependence. Departed offices submit no discretionary actions, and a trusted server-only continuation exists if both depart. An in-process lock protects concurrent calls in a single process.

The first move is validated with a detached engine transition, discarded, not sent to players. This is a conservative prototype with overhead; production should expose pure prevalidation, normalize errors, and avoid timing side channels. No shared DB transaction, committed-retry receipts, reconnect token, deadline scheduler, authentication, tournament policy or HTTP route yet. No UI change. Role-filtered view exposes only the caller's pending move, role orders, department forecasts and investigations; never export the private save as an API response.

## Capitalization/GDP

capitalization16.py calculates an exact opening-to-closing bridge:
C0=sum(p0*q0); C1=sum(p1*q1). Change in C equals price effect sum(q0*dp), net share quantity effect sum(p0*dq), and interaction sum(dp*dq). Ratio percentage-point effects divide these by opening GDP times 100; denominator effect is 100*C1*(1/G1-1/G0). Both identities checked numerically. Sector attribution is retained; secondary flows are not issuance. The GDP proxy and opening synthetic share assumptions are unchanged.

Next research acceptance: preregister policy alternatives against a status-quo reference, fixed seed/scenario grid before examining results, no peeking at latent future. Suggested 4 scenarios x 25 seeds x 5 alternative strategies = 500 pairs (100 references reused, 500 alternative paths). Hold out additional seeds from calibration. Report each scenario and severe-event stratum, policy tradeoffs, joint mandate success, financing constraints, and no fabricated win rate. Separate primary issues and delistings in a later quantity reconciliation; bridge currently attributes their net effect. Do not equate aggregate synthetic GDP with actual trailing-four-quarter GDP. Full 500-pair run and evidence-based calibration remain open.

## Verification

python -m unittest discover -s tests -p 'test_saves16.py' -v
python -m unittest discover -s tests -p 'test_capitalization16.py' -v

Tests cover registry, engine manifest, pending restore, monthly/crisis replay, concurrent arrival order, corruption, unauthorized role, private field filtering, and exact attribution. Existing CI also verifies the unchanged legacy fingerprint. Do not deploy or migrate existing saves.
