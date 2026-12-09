# GAME-16.4B — economic transmission, not target fitting

User acceptance principle (2026-12-09): the national goals need not be attained; what matters is how decisions propagate through the economy. Success frequency, 66% capitalization and 2% average growth are descriptive outcomes, not merge or calibration gates. A policy can fail or reverse sign because of approvals, timing, shocks, financing, feedback or institutional constraints. Do not select seeds or coefficients to improve wins.

## Existing engine audit

The pinned GAME-14 engine is unchanged. Read the following as model structure, not measured Russian causal effects:

- macro_lab.pressure uses the preceding 18 rate observations: the demand window is indices -12:-2, the price window -18:-8. A single monthly rate observation can enter demand after two newer monthly observations, and inflation after eight. Expectations are current rather than historical, so real-rate gap changes can occur immediately through expectations. FX and floating-rate debt-service channels operate sooner. Core monthly settlement uses the end-of-month announced rate; daily indicative quotes are not settled balance-sheet prices.
- macro_lab.Lab.macro: growth is a persistent annual-rate proxy (0.88 previous + 0.12 structural level), with rate gap, stress, approved fiscal impulse, tax drag, export capacity, technology and regional/SFR arrears; the core applies weighted newly defaulted principal and bank crisis losses to growth afterwards. The fiscal impulse is approved discretionary spending, not necessarily funded cash expenditure. This is a material audit candidate, not an instruction to force positive GDP.
- core.advance: refinancing is constrained by stress, interest coverage, credit supply, prudential settings and supplier pressure. Default losses are recognized when status becomes default, not at subsequent bankruptcy. CorporateLab.workout allows bounded voluntary maturity extension for a going concern, with no forgiven principal.
- fiscal.funding: funding gap comprises deficit + prior arrears + redemptions; Fund withdrawals, bond issuance, available Treasury cash and cancellation of planned saving/recapitalization determine closing arrears. Debt ceiling, auction demand and coupon/refinancing obligations are distinct constraints. Avoid assuming a fiscal package is fully financed just because it passed voting.
- institutions.political_update: minister confidence change before clipping includes +0.25 times actual growth, -0.8 household pressure, -0.45 regional pressure, -0.35 security pressure, -2 times arrears capped at 3 trn and -0.25 for an unapproved bill. EventMarketLab applies trust adjustment to prior capital. Persistent confidence below 30 leads to warnings and stochastic dismissal; this is fictional. Record the algebraic contributions, not a purported causal estimate of political behavior.

## Independent controlled experiment

Preregistered protocol research/game16_4b_transmission_protocol.json, commit 53d83514f4d7df98c378692eb39b172e31cc2b8b. 4 scenarios x 6 new seeds x 11 policies = 264 paths, 240 matched comparisons, 12,936 month closes. No reuse of GAME-16.4 holdout seeds. The adaptive status_quo policy from GAME-16.4 supplies the common background decisions.

Ten isolated interventions: +1 / -1 pp relative to the reference rate proposal at the first eligible meeting; +0.2 / -0.2 trn expenditure adjustment in one monthly package; +1 pp VAT proposal in one monthly package; extra 0.5 trn repo request, -0.25 bn equivalent CB FX operation, -0.25 prudential review, 0.05 trn voluntary IPO request, and infrastructure review at first available staff/eligibility window. All existing approvals, maturity delays, instrument constraints and agent decisions remain in force. After an intervention the policy is adaptive; paired differences include downstream policy feedback. No claim that all other realized decisions or shocks remain identical; exogenous RNG seed and scenario are matched.

Capture proposed/actual rate, board votes, fiscal approval/rejection stage, order status and actual amount; no action if no eligible window. Compare all assigned paths (intent-to-treat) at months 1,3,6,12,18,24,49 from campaign start; record actual intervention month and report accepted subsamples descriptively, not as randomized causal estimates. Record month-by-month fiscal reconciliation, interest and principal obligations, refinancing, defaults, capital, inflation, real income, employment, risk, market capitalization and political capital. No forced approvals or exact sign gate. Forecast calibration remains offline; do not activate prior challenger simply because its point error improved.

## Structural accounting prototypes

economy/structural16_4b.py contains small, deterministic, separately tested primitives, not an integrated replacement engine:
- bank deposit withdrawal extinguishes a liability and consumes settlement cash while investor cash rises equally, constrained by available deposit and liquidity floor;
- CAPEX payment transfers actual company cash to supplier, preserves debt-service buffer, creates installed capital and work in progress, allows commissioning and depreciation;
- admission of existing equity changes listing status, no new shares or proceeds; primary issue separately transfers investor cash to issuer, expands share count only by purchased units;
- steady-state enterprise valuation based on positive unlevered FCF, explicit discount/growth assumptions and net debt, rejects nonconvergent conditions; not a universal traded-price model;
- trailing nominal GDP sums four consecutive quarterly real flows multiplied by explicitly supplied deflators.

These primitives demonstrate identities and conditional responses, not empirical coefficients, new in-game channels or a complete national stock-flow-consistent model. No data are inferred from the 66% goal. Integration requires explicit investment/savings behavior, actual domestic/import supplier value-added, capital installation lags, credit/deposit balance accounting, calibrated deflator, earnings/valuation model, issuer share universe and a new engine identifier plus save/API isolation. Do not graft them onto the accepted engine or existing saves silently.

CI: unit tests, full baseline smoke for every intervention, four scenario shards, strict completeness gate, aggregate report and existing mandatory browser/legacy checks. Prior accepted production and research save manifests untouched. No deployment.
