# GAME-16.4 source and market-structure audit (2026-12-09)

This note is an independent scope audit, not a source-data import or a change to the preregistered matrix. No coefficients or starting values changed. Public documents consulted for individual facts only; no source tables or PDFs redistributed.

## Dated external checks

| Datum | Reference period | Value | Source |
|---|---|---|---|
| Russian listed equity market capitalization, rounded | 2025 year end | 53 trillion RUB, 25% GDP | Bank of Russia research department, Financial Instruments Review 2025, p. 34, footnote 1: https://www.cbr.ru/collection/collection/file/59743/fi_review_2025.pdf |
| Equity capitalization (more precise rounded figure) | 2025 year end | 52.6 trillion RUB | Bank of Russia 2025 results, https://www.cbr.ru/about_br/publ/results_work/2025/obespechenie-ustoychivosti-finansovogo-rynka/ |
| GDP at current prices, second estimate | 2025 | 214.261 trillion RUB | Rosstat, 10 April 2026, https://rosstat.gov.ru/storage/mediabank/52_10-04-2026.html |
| Listed equity market capitalization/GDP | September 2026 / 1 October 2026 | 43.7 trillion RUB; 19.6% GDP | Bank of Russia, draft financial market development directions 2027–29, 5 November 2026, p. 126: https://www.cbr.ru/Content/Document/File/198267/onrfr_2027-29_pr.pdf |
| Market capitalization reported by MOEX | 30 September 2026 | 43.8 trillion RUB | MOEX Q3 2026 results, https://www.moex.com/n106370 |
| Official national objective | 2030, 2036 | 66%, 75% of GDP | Bank of Russia shareholder value program, https://www.cbr.ru/issuers_corporate/shareholder_program/ |

The 2025 research review uses market values of Russian listed companies based on MOEX and SPB exchange data (issued shares times MARKETPRICE3), not index free-float market capitalization. The research review is not an official policy position. The 2026 document is explicitly a draft. Do not mix the 2025 and September 2026 dates, venue universes, valuation definitions or rounded figures. The official yearly measure requires matching resident issuer universe, all eligible venues, valuation date and nominal GDP for the reporting year. The Rosstat methodology listing identifies MinFin order 106 of 1 April 2025 (https://rosstat.gov.ru/storage/mediabank/FP1605_N.htm); the accessible search excerpt confirms the annual ratio, but full legal text access was not available at review. Check current operative methodology and duplicate/ISIN treatment before importing. No claim that these are the most recent December values.

## Existing model scope

market_feedback11.py: opening GDP proxy 235.067 trillion RUB, 25% assumed opening cap, implied 58.76675 trillion RUB; the proxy uses CPI and simulated real growth, not a measured GDP deflator. Market weights are synthetic, price index base 100. September 2026 figure is lower than the assumed game opening, but comparison is date-mismatched: not sufficient evidence to substitute a new baseline. At the existing fixed GDP, 66% would require about 155.14 trillion RUB, 2.64 times the modeled opening. At 19.6% starting ratio, the target requires 3.37 times the ratio. If the denominator grows, absolute cap must grow faster. These are arithmetic hurdles, not a forecast.

## Structural findings in unchanged engine

- market_engine.daily_market: closing sector prices respond to modeled real growth, oil, long-yield changes, stress, default/bank losses, shocks and the bounded risk overlay. No explicit issuer-level discounted earnings/free cash-flow or sustainable valuation multiple model. Dividends appear separately in an illustrative index, not a full company distribution/cash-flow linkage. Do not inflate price growth with arbitrary target multipliers.
- settlement13.initialize: 98% opening equity is passive; only 2% allocated to the tracked tradable portfolios. Total tracked cash starts at 2 trillion RUB. settlement.check reconciles cash exactly to opening cash less primary issuance, OFZ purchases and private bank recap plus tracked coupon/redemption receipts. This is intentionally a small closed investor subsystem, not total household and corporate financial wealth; no ongoing savings inflows or deposit transfers into the closed system. Desired asset allocation is not itself a cash flow.
- game12 and game13 primary issuance: amount <=0.10 trillion per order, bounded by staff, rating, willingness/consent, demand and actual investor cash. Primary proceeds purchase new units at the prevailing sector price. For an IPO this only registers newly issued shares, rather than recognizing the pre-existing shares of a previously unlisted company when admitted to trading. A real IPO can add existing equity market value without identical new cash inflow. Distinguish listing existing equity (ownership/float changes) from primary cash financing and secondary sales. Never credit fictitious cash to an issuer.
- Bankruptcy delisting removes all allocated shares of the issuer; sector prices also include default loss feedback. Examine issuer-level price versus quantity loss attribution for overlap, but do not assume double counting without reconciliation. Secondary transactions conserve shares and investor cash; they do not directly increase total shares.

## Candidate next version, subject to paired results and separate acceptance

1. Reconstruct a date-consistent, permitted public reference universe by issuer, equity class, outstanding shares and valuation definition; separate full market cap from float and avoid duplicate trading venues. Model annual GDP from four quarterly nominal flows using separately justified deflator. Preserve reference engine and save adapter.
2. Build stock-flow-consistent issuer-level existing equity and new issuance ledger. List an existing firm only after voluntary agreement and modeled eligibility; credit no cash for pre-existing shares. New issuance dilutes and credits actual proceeds. Track divestment and float separately; loss recognition reconciled at issuer and sector level.
3. Link investor portfolio changes to modeled savings from household income, deposit maturity/withdrawal and institutional contributions, with matched bank liability/cash movement and affordability limits; no conversion of all observed deposits into equity. Include crowding-out of bonds and deposits.
4. Evaluate valuation using modeled earnings, leverage, risk-free yield, risk premium and payout with bounded, empirically motivated scenario assumptions. Calibrate on pre-2026 data where permitted, freeze coefficients before holdout, compare against persistence. Reuse 500-pair protocol and new independent holdout; assess separate growth/inflation/bank/fiscal tradeoffs. If goals remain unattainable, report that rather than guaranteeing a win.

The balance experiment remains deliberately unchanged. No production, VPS, database or saved campaigns modified.
