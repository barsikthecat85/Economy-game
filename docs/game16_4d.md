# GAME-16.4D — aggregate supply disruptions

Separate experimental version 0.13.0, local in-memory terminal only. PR 30 structural candidate remains the control. No modification of the accepted engine, production application, VPS, databases, replay registry or saved games.

## Economic event types
Fictional global raw-material supply disturbances, domestic fuel shortages, digital service outages, energy availability and logistics interruption. Causes can be accidents, natural hazards, conflict or technology failure. Only economic consequences are represented. No physical sites, operational details, attack choices, vulnerability assessment or real-world likelihood estimates.

## Transmission
The synthetic seeded event stream is independent of player decisions and has a pacing parameter, increased during the existing fictional severe escalation. Each event decays gradually. For fuel, a finite normalized buffer releases supply up to its available stock and rate limit; unsatisfied demand remains a shortage. Inventory replenishes only on undisrupted days; stock identity and shortage identity checked daily. All inputs are illustrative game parameters.

Global raw-material disruption changes the temporary global oil-price premium. Only the change of that premium is applied to the inherited oil-price path, preventing repeated compounding of a fixed premium. Existing bounds on oil price remain; near bounds the reversal need not be exact. The resulting oil price enters existing trade, fiscal and company channels. Domestic fuel availability affects internal cost pressure separately; global supply pressure passes partially into that cost proxy. Domestic fuel disruption does not mechanically increase world oil prices.

Monthly averages of fuel shortage, digital, power and logistics availability lower output via explicit hypothetical reduced-form sensitivities. Changing fuel cost, power and logistics pressure affect inflation, and digital/logistics gaps affect stress. Existing interest-rate, credit, fiscal, political and price feedback loops remain active. The new direct contributions are reported separately from subsequent indirect effects. No money or budget appropriation is created; no automatic policy responses or rewards. The digital channel represents aggregate availability/output and stress, not explicit payment settlement failure. No detailed repair budget, private inventory transactions, fuel retail-price index, measured price elasticity, physical infrastructure or national resource balance is claimed. Parameter calibration and sector-specific cash-flow effects remain follow-up gates.

Player receives a dated fictional notice at the next boundary; no future severity/duration data are sent. Monthly report released with CPI, nine accessible information icons in crisis desk. No attack controls. Both offices retain existing policy instruments and authority limits.

## Acceptance
Six tests for distinct channels, buffer recovery, seed repeatability, disabled equivalence, paired monthly macro effects and publication/HTML; four full same-seed campaign pairs (8 paths, 392 closes) across all four scenarios; browser tests of both roles, responsive layout and keyboard help. Financial and share/FX identities mandatory. No success frequency or objective attainment gate. No positive sign required for downstream effects. Results conditional on small fictional sample, not estimates of economic damages or actual event probabilities.

Run locally only: python -m economy.terminal16_4d --role cb --port 8798. Do not deploy or migrate existing saves.
