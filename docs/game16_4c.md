# GAME-16.4C — separate structural candidate 0.12.0

Purpose: plausible causal mechanisms and adverse effects, not a higher score. The reference GAME-14 engine (0.11.0, 37-file pinned manifest) remains the accepted control; production 0.5.0, the GAME-16.1 replay registry and PostgreSQL API are unchanged. The candidate is in-memory and loopback-only, not an accepted save version. No deployment.

## Implemented integrations

- At the existing month-end settlement boundary, investment uses prior available firm cash, announced financing rate, previous spread/stress and EBITDA-to-book-assets return proxy. Existing debt service, overdue amounts and estimated interest are reserved. No automatic loan or transfer from the state budget. Current pending primary-issue cash is made available by the original authority layer later; CAPEX can use it in a subsequent month. This shares the existing month-end rate approximation; it is not a continuous daily investment engine.
- Payment leaves the company's cash and accumulates in a separate supplier receipts sleeve. No synthetic cash creation, no immediate GDP credit merely from paying a supplier. The firm book asset includes work in progress, while productive capital excludes it until the specified commissioning lag. Depreciation applies to installed assets. Cash, productive assets, WIP and supplier receipts are reconciled on each transaction. Distressed firms do not start or commission projects; stranded WIP remains in their book assets, not an assumed recovery value.
- Capacity changes affect EBITDA through an explicit elasticity and potential-output growth through an explicit represented-output share and the previous 0.12 partial-adjustment term. This is a hypothesis, not a measured national-accounting contribution. The capital stock is valued at synthetic book cost, without a separate investment-goods deflator. No additional investment demand multiplier; the capacity channel can be negative, and the loss of cash can worsen corporate refinancing/default risk. No target-dependent coefficients.
- Existing share admission on a successful, voluntary IPO is separated from primary financing. Existing owner shares are added to the passive register at a provisional positive book-equity valuation divided by the current sector price. Admission contributes no issuer/investor cash; actual primary shares and proceeds still use the original settlement and consent constraints. This book proxy is NOT calibrated market fair value, free float, a new cash flow or a guarantee of placement. Existing shares can be lost when issuer delists. Secondary trading remains conserved.
- Capital report published at the same lag as the existing bank/corporate release. Nine explicit information icons, Russian labels and units in the local GAME-15 terminal, both offices. No raw future data or scenario internals. Existing terminal default unchanged.

## Independent sensitivity experiment (fixed before reading results)

Seeds 165000–165002, four scenarios, two released-data policies (status quo and market development); each cell runs the accepted reference and three candidate variants. 96 full paths, 72 paired comparisons, 4,704 monthly closes. No success frequency or 66% target gate. Validate monthly budget/debt/fund/bank equity, share and FX conservation, matching severe escalation by seed and accounting of CAPEX/admission. All assumption sets are illustrative, not statistically calibrated:

| Parameter | Low | Candidate | High |
|---|---:|---:|---:|
| Maximum monthly CAPEX / productive assets | 0.6% | 1.2% | 1.8% |
| Annual depreciation (simple monthly accrual) | 6% | 6% | 6% |
| Commissioning lag | 6 months | 3 months | 2 months |
| Output elasticity | 0.20 | 0.30 | 0.40 |
| Represented output share | 15% | 25% | 35% |

No automated promotion on favorable outcomes. Report differences in growth, CPI, rate, arrears, debt, bank capital, credit losses, real income, political confidence, capitalization and investment/admission flows at 1,3,6,12,24,49 months. Full matrix must complete with unique keys; preserve raw reports. With candidate switched off, test equality with the old session.

## Fiscal approval diagnostics

In GAME-16.4B all 72 early fiscal pulse proposals were rejected; do not conclude accepted fiscal policy has zero economic effect. At reference monthly closes 1,4,12,24, if the finance office is active, compute detached one-close counterfactuals from the actual opening state and ordinary agent votes: neutral package vs +0.2 or -0.2 trn expenditure, or +1 pp VAT proposal. Same pre-settled transactions, same random stream, no forced vote, no applied alternative state. Record rejection stages, actual approval, growth/deficit/arrears/debt changes and tax scheduling. Conditional approved-only means are descriptive (not randomized estimates), no implied fully funded stimulus, no claim of later VAT effects from one close. The VAT reform's original three-turn implementation delay remains. Follow up with approved multi-month paths and budget cash allocation modeling before changing fiscal transmission.

## Remaining integration gates

Do not pretend partial ledgers constitute a complete national SFC model. Household saving/income, bank deposits and reinvestment need an integrated matched liability/asset ledger: current bank_balances derives funding as a residual, so adding a deposit sleeve today risks double counting. Independent deposit-flow primitive exists but is not yet attached. Fundamental valuation prototype remains offline; issuer earnings, taxes, investment, risk premium, leverage, nonconvergent valuations and actual issuer universe need independent data and a new pricing link. The existing GDP denominator remains the CPI-based annualized proxy; four-quarter flow/deflator prototype is not yet an official GDP estimate. Need dated source anchors and vintage handling, new immutable engine registry/save adapter, API and network browser acceptance before release. Candidate parameters and data scope need verification independent of target attainment. No production authorization.
