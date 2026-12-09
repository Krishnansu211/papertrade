# Limitations and known gaps

*Paper-trading platform for Indian markets (demo, virtual money). Written December 2026 for backend steps 1 to 12 (155 automated tests). The frontend and the Clerk login are not covered here, because they are not built yet.*

## How to read this document

Each row has an ID so it can be referenced in the report and in commit messages. **Severity** describes how serious the gap would be in a **real product**, not in this student project.

| Severity | Meaning |
|---|---|
| Critical | Would make a real product impossible or illegal without this. |
| High | Correctness, security or scale problem that should be fixed before real use. |
| Medium | Missing or simplified feature that users would notice. |
| Low | Minor limitation or polish. |
| Info | A deliberate simplification of the demo. Nothing to fix. |

## Summary

**117 items** in 12 areas.

| Area | Critical | High | Medium | Low | Info | Total |
|---|---|---|---|---|---|---|
| Simulation boundaries (by design) | 0 | 0 | 2 | 0 | 4 | 6 |
| Market data | 0 | 3 | 7 | 1 | 1 | 12 |
| Accounts and security | 0 | 3 | 9 | 5 | 0 | 17 |
| Wallet | 0 | 0 | 4 | 2 | 0 | 6 |
| Trading engine | 0 | 3 | 10 | 5 | 0 | 18 |
| Mutual funds | 0 | 0 | 6 | 3 | 1 | 10 |
| IPOs | 0 | 0 | 2 | 5 | 0 | 7 |
| Watchlists, alerts and notifications | 0 | 0 | 1 | 4 | 1 | 6 |
| Architecture and operations | 0 | 3 | 7 | 5 | 0 | 15 |
| Testing and verification | 0 | 0 | 4 | 1 | 1 | 6 |
| Real-world and regulatory gaps | 5 | 4 | 1 | 0 | 0 | 10 |
| Project housekeeping | 0 | 0 | 0 | 4 | 0 | 4 |
| **All areas** | **5** | **16** | **53** | **35** | **8** | **117** |

## What has been verified to work

- All automated tests pass (142 confirmed on the developer's machine at step 11; 155 after step 12 in the build environment).
- Live prices for all 28 instruments through Yahoo Finance were observed on the developer's machine.
- 11 real mutual funds were imported from mfapi.in and their NAVs loaded.
- Money safety rules are covered by tests: the wallet ledger always adds up to the balance, failed trades change nothing, orders cannot fill twice, SIP installments and IPO allotments cannot run twice for the same date.

## Simulation boundaries (by design)

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| SIM-01 | All money is virtual. There are no real funds, bank transfers, UPI payments or withdrawals. | The platform cannot be used for real trading or investing. | By design. A real product needs a SEBI-registered broker and RBI-regulated payment partners. | Info |
| SIM-02 | KYC is mocked. Onboarding approves instantly after a PAN format check. No DigiLocker, CKYC, e-sign or document check. | Identity is never verified, so one person can hold many accounts. | Real KYC provider in a production version (see REG-03). | Info |
| SIM-03 | There is no exchange connectivity. Our own engine fills orders against a stored price snapshot instead of NSE or BSE matching. | Fills do not reflect real order books, liquidity or queue priority. | By design. | Info |
| SIM-04 | There is no depository or settlement. Holdings are database rows with no demat, no T+1 settlement and no delivery. | Not a record of ownership in any legal sense. | By design (see REG-02). | Info |
| SIM-05 | F&O (futures and options) is not built. The tables exist but no code uses them. | The navbar and landing page promise F&O, so the backend does not yet cover it. | Build last if time allows: Black-Scholes simulated option chain, futures priced from spot. | Medium |
| SIM-06 | The market-wide lists (movers, sectors, breadth) cover only 20 hand-picked stocks, and index membership is a simplified subset of the real Nifty and Sensex. | Numbers such as top gainers describe our small universe, not the whole market. | Load the full Nifty 500 list into the instruments table. | Medium |

## Market data

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| DAT-01 | Stock, ETF and index prices come from Yahoo Finance through the unofficial yfinance library. There is no SLA and no official API. It can be delayed, throttled or break without notice. Yahoo's terms and yfinance's own disclaimer limit use to personal and research purposes. | Acceptable for a student project. Not acceptable for a public product that shows or redistributes market data. | Licensed data vendor or broker API in production (see REG-09). Keep the provider interface: only one class changes. | High |
| DAT-02 | Prices are not real-time. They refresh every 15 seconds from a snapshot. There is no tick stream, no WebSocket push and no market depth. | The latest price can be up to 15 seconds old. Fast moves between refreshes are missed. | Shorter interval, batch download, then a streaming feed. | Medium |
| DAT-03 | Yahoo is called once per symbol, 28 symbols every 15 seconds (roughly 110 requests a minute). This has not been tested during busy trading hours. | Rate limiting or blocking is possible on a real trading day. The app would then fall back to simulated prices. | Batch requests, longer interval during quiet periods, cache. Test on a weekday. | Medium |
| DAT-04 | When Yahoo fails, the app silently falls back to a simulated random walk. Each quote carries a source flag (LIVE or SIMULATED), but nothing forces a screen to show it. | A user could see simulated prices believing they are live. | Always show the source badge in the UI. Store the source on orders (see TRD-08). | High |
| DAT-05 | Simulated prices are not market data. They move about 0.06 percent per step, stay within 10 percent of the previous close, and volume is invented. | Useful only to keep the demo moving. | By design. | Info |
| DAT-06 | Charts are daily candles only. There are no 1-minute, 5-minute or hourly candles, and today's candle is not built from live prices. | No intraday chart, which is the first thing traders look at. | Candle-builder job that aggregates snapshots into the price_candles table. | Medium |
| DAT-07 | If Yahoo history fails, the simulator generates a chart and it is stored permanently in price_candles. The candle table has no source column, so fake history cannot be told apart from real history later. | A real stock can end up with a fake but real-looking chart that is served forever. | Add a source column, do not cache simulated history, or label it in the response. | High |
| DAT-08 | No corporate actions: splits, bonus issues, dividends, mergers and delistings are not handled. Candles are not adjusted. | A split would break average prices, holdings and charts. | Corporate-action table plus an adjustment job. | Medium |
| DAT-09 | No company fundamentals. The instrument_details table is empty: no market cap, P/E, 52-week range, about text, financials or news. | The stock page cannot show the usual key statistics. | Fetch from Yahoo info or a free fundamentals source and store it. | Medium |
| DAT-10 | Exchange holidays and special sessions are not modelled. The HOLIDAYS list is empty and there is no Muhurat trading or special session. | The market can show as open on a holiday when market-hours enforcement is on. | Fill HOLIDAYS from the official NSE list each year. | Medium |
| DAT-11 | Mutual fund NAVs come from mfapi.in, a community-run service with no SLA. A fund that has never been fetched cannot be bought if the service is down (503). NAV is refreshed hourly. | Mutual fund features depend on a free service you do not control. | Cache is already stored in mf_nav. Add a second source such as the AMFI NAV file. | Medium |
| DAT-12 | index_constituents is seeded, but no endpoint reads it. Sector tags are hand-assigned. | No Nifty 50 constituents list, and sector data may not match official classification. | Add a constituents endpoint, use official sector data. | Low |

## Accounts and security

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| AUTH-01 | No email verification. The email_verified column is never set. | Anyone can register with an email they do not own. | Verification email with a signed link. | Medium |
| AUTH-02 | No forgot-password or password-reset flow, and no change-password endpoint. | A user who forgets the password is locked out. | Reset by email token, plus a change-password endpoint. | High |
| AUTH-03 | No OTP or two-factor authentication, and no phone verification. | Brokers are expected to enforce 2FA on login. | TOTP or SMS OTP step. | Medium |
| AUTH-04 | No rate limiting or account lockout on login, register or any other endpoint. | Passwords can be guessed by brute force, and public endpoints can be hammered. | Rate-limit middleware (per IP and per account) and temporary lockout. | High |
| AUTH-05 | Access tokens cannot be revoked. Logout revokes only the refresh token, so a stolen access token stays valid for up to 30 minutes. A blocked user, however, is rejected immediately. | Short window of exposure after logout or theft. | Shorter token life, or a token blacklist. | Medium |
| AUTH-06 | No session list and no log out of all devices. Expired or revoked refresh tokens are never deleted. | Users cannot see or end other sessions. The table grows forever. | Sessions endpoint and a cleanup job. | Low |
| AUTH-07 | Registration reveals whether an email or phone is already registered (EMAIL_TAKEN, PHONE_TAKEN). | Allows checking whether a person has an account. | Generic response plus email confirmation. | Low |
| AUTH-08 | SECRET_KEY accepts the default value change-me. The app starts normally and only warns when tokens are signed. | If deployed with the default key, anyone can forge login tokens. | Refuse to start with a weak key outside development. | High |
| AUTH-09 | No admin tools. The ADMIN role and require_admin exist but no endpoint uses them. | Cannot block users, manage IPOs or inspect data without editing the database. | Admin router: users, IPOs, instruments, audit log. | Medium |
| AUTH-10 | Password policy is basic: 8 or more characters with a letter and a number. No breached-password check. | Weak but allowed passwords. | Check against a breached-password list. | Low |
| KYC-01 | The PAN is stored only masked, so duplicate PANs cannot be detected. A person can open unlimited accounts. | Defeats one-person-one-account rules. | Store a salted hash of the PAN for duplicate checks. | Medium |
| KYC-02 | No document upload, no rejection flow (KycStatus.REJECTED is never used), and DOB and PAN cannot be edited after onboarding. No address, bank or nominee details. | Profile is far simpler than a real broker account. | Extend the profile and add a review step. | Low |
| KYC-03 | The avatar is just a URL. It is not checked to be an image, and the user's browser will load whatever address was saved. | Privacy leak to third-party servers and possible broken images. | Upload and store the image yourself, or restrict allowed hosts. | Low |
| KYC-04 | No data export or account deletion, and no consent record. | Not aligned with the DPDP Act principles. | Export and delete endpoints plus consent logging. | Medium |
| SEC-01 | Public endpoints (instruments, market, mutual funds, IPOs, candles) need no login and are not cached. Some trigger network calls (candle backfill, NAV fetch). | Anonymous traffic can cause load on the app and on the data providers. | Rate limit, cache, protect the expensive calls. | Medium |
| SEC-02 | requirements.txt has no version pins. A fresh install pulls whatever is newest (we already saw FastAPI and Starlette move between installs). No dependency vulnerability scan. | Builds are not reproducible, and a new release can break the app. | pip freeze into a pinned file, and run pip-audit. | Medium |
| SEC-03 | No HTTPS setup, security headers, request-size limits or Docker or reverse-proxy configuration. | Needed before any real deployment. | Reverse proxy with TLS, security headers, body size limit. | Medium |

## Wallet

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| WAL-01 | Add funds, withdraw and mutual fund purchases have no idempotency key. Only order placement does. | A double click or a retry can add money or buy units twice. | Same Idempotency-Key support as orders. | Medium |
| WAL-02 | The ledger is append-only by convention only. Nothing in the database blocks an UPDATE or DELETE. | A bug or a manual edit could change history. | Database trigger, or a restricted database role. | Medium |
| WAL-03 | No automatic reconciliation. Tests prove that the sum of the ledger equals cash, but no job checks this in a running system. | A silent drift would go unnoticed. | Nightly reconciliation job that alerts on mismatch. | Medium |
| WAL-04 | A user has two balances: available cash and blocked money (IPO bids). The cash shown by /auth/me and /funds/balance is available cash only. | A screen that shows only cash can look as if money disappeared during an IPO. | Show cash, blocked and total together. | Low |
| WAL-05 | Deposits have no daily or total limit (one crore rupees per request, unlimited requests). | Irrelevant for virtual money, but a real product needs limits. | Limits per day and per account. | Low |
| WAL-06 | No statements: no ledger export, no contract notes, no tax or P&L report. | Users cannot download records. | CSV and PDF export. | Medium |

## Trading engine

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| TRD-01 | Realized profit is not stored. Only unrealized P&L on current holdings is shown. Trades carry no profit figure and the positions table is unused. | No realized P&L, trade-wise profit or tax statements. | Add realized_pnl_paise to trades (migration 0002), computed at sale time. | High |
| TRD-02 | Average price excludes charges and there are no tax lots (FIFO). | Cost basis for capital-gains tax cannot be computed. | Store buy lots and match sales to lots. | Medium |
| TRD-03 | Pending BUY limit orders do not reserve cash. Funds are checked at placement and again at fill, and several pending buys can together exceed the cash. | A pending order can be REJECTED later because the cash is gone. | Reserve cash using blocked funds, as IPO bids do. | Medium |
| TRD-04 | Orders never expire. There is no DAY validity, so a pending limit order stays until it is cancelled. | An old order can fill days later at a surprising time. | Expire pending orders at 3:30 PM IST. | Medium |
| TRD-05 | Limit orders are checked only on 15-second snapshots, and fill at the snapshot price. | A price that touches the limit between two refreshes is missed. | More frequent checks, or evaluate on every price update. | Medium |
| TRD-06 | Every fill is complete and instant. No partial fills, no liquidity or volume check, no slippage, no market impact. | Large orders behave unrealistically. | By design for a simulator. Optional volume cap. | Low |
| TRD-07 | Market orders fill at the last snapshot, which can be stale (up to the refresh interval, or much older if the provider has failed). There is no staleness guard. | A trade can execute at an old price. | Reject or warn when the snapshot is older than a threshold. | High |
| TRD-08 | An order does not record whether its price was LIVE or SIMULATED. | A trade made during a Yahoo outage executes at a simulated price with no trace. | Add price_source to orders (migration 0002). | High |
| TRD-09 | Only Market and Limit orders. No stop-loss, SL-M, order modification, bracket or cover orders, GTT, or after-market orders. The trigger_price column and the SL type are unused. | Common order types are missing. | Add stop-loss first, then modify. | Medium |
| TRD-10 | Delivery only. No intraday, no margin or MTF, no short selling, and no 3:20 PM square-off. The positions table is unused. | Matches a basic investing app, not an active-trading app. | Positions and square-off job. | Medium |
| TRD-11 | Market-hours enforcement is off by default, so orders fill 24 hours a day, even on weekends, at the last price. When it is on, the pre-open session is not tradable and holidays are unknown. | Unrealistic by default. Chosen so the demo works at any time. | Turn on ENFORCE_MARKET_HOURS and fill in HOLIDAYS for realism. | Medium |
| TRD-12 | No price bands or circuit limits on orders, and tick size and lot size are not enforced. A limit price can be any positive amount. | Absurd limit prices are accepted. | Validate against the previous close band and tick size. | Low |
| TRD-13 | Charges are approximate. Rates are fixed constants in one file and may differ from current official rates. DP charges are not included, ETFs and newly listed IPO stocks are treated as ordinary equity, and only NSE exchange rates are used. | Totals can differ slightly from a real broker contract note. | Check the rates against a current broker charge page before presenting numbers as exact. | Medium |
| TRD-14 | Day P&L is quantity now multiplied by (price minus previous close). It ignores shares bought or sold today. | Wrong on days with trading activity. | Compute from trades plus holdings at the day's start. | Medium |
| TRD-15 | No portfolio history. Nothing records portfolio value over time. | No performance chart, XIRR or day-wise statement. | Daily portfolio snapshot table and job. | Medium |
| TRD-16 | Only per-order limits (100,000 shares and one crore rupees). No daily limits or risk checks. | No protection against runaway or abusive activity. | Risk management layer. | Low |
| TRD-17 | Order lists can be filtered by status only, not by date or symbol. | Harder to find old orders. | Add filters. | Low |
| TRD-18 | Deactivating an instrument (is_active false) would make it impossible to sell shares of it. | A delisting could trap holdings. | Allow sell-only for inactive instruments. | Low |

## Mutual funds

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| MF-01 | Redemptions credit cash instantly. Real redemptions take one to three business days. | Simplification. | By design. | Info |
| MF-02 | No NAV cut-off time. A purchase always uses the latest stored NAV, which may be the previous business day's. | Units are not allotted at the NAV a real fund would apply. | Cut-off logic and next-NAV allotment. | Medium |
| MF-03 | No exit load, lock-in (ELSS), expense ratio, stamp duty, capital gains tax or IDCW (dividend) payouts. | Returns are shown before costs and tax. | Add fee and tax rules. | Medium |
| MF-04 | SIPs are monthly or weekly only, on days 1 to 28. No daily SIP, end date, step-up, SIP top-up, switch, STP or SWP. | Less flexible than real apps. | Extend the SIP model. | Medium |
| MF-05 | A failing SIP never pauses itself. It records FAILED every period and continues. | Endless failed attempts and notifications. | Auto-pause after a number of failures. | Low |
| MF-06 | SIPs run in a scheduled job that reads the server's date. They execute shortly after the date begins, use the latest NAV, and do not retry later the same day. | If cash arrives an hour later, that installment is already marked failed. | Retry window. | Low |
| MF-07 | The catalogue holds only funds you import plus one seeded fund. The import picks the first Direct and Growth search match, which can be a different fund from the one you meant (a Nifty 50 search returned a Midcap fund). Category comes from the import command, not from fund data. AMC, risk level, expense ratio, AUM and ratings are missing. | Fund pages are thin and a wrong fund can be added by mistake. | Check the printed name after each import. Import by exact scheme name. | Medium |
| MF-08 | Returns are 1-month, 3-month, 6-month and 1-year only. No 3-year, 5-year, since-inception, CAGR or SIP returns. | Missing the figures investors compare funds by. | Compute longer periods from stored NAV history. | Medium |
| MF-09 | The portfolio summary excludes mutual funds, and there is no combined net-worth endpoint. Mutual fund profit is unrealized only. | The dashboard needs two calls and has to add them up. | Combined summary endpoint. | Medium |
| MF-10 | Units are rounded down to four decimals, so a fresh purchase can show a loss of about one paisa. | Cosmetic. | None needed. | Low |

## IPOs

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| IPO-01 | IPO data is fictional and comes only from the seed file. There is no admin screen to create or edit IPOs. Seeded dates are relative to the day you seeded. | Cannot show real IPOs. | Admin endpoints (see AUTH-09). | Medium |
| IPO-02 | Only the retail category with cut-off price bids and a Rs 2,00,000 cap. No NII, QIB or anchor categories, no price-band bidding, no multiple bids, no modification (only cancel and re-apply), and no UPI mandate or approval step. | Simplified compared with real applications. | Extend if needed. | Low |
| IPO-03 | Subscription is a fixed seeded number. It does not grow during the issue and there is no category-wise subscription or grey market premium. | Open IPOs look static. | Simulate daily subscription growth. | Low |
| IPO-04 | Allotment is a one-lot lottery with chance 1 divided by subscription (everyone is fully allotted at 1x or below). Real allotment has category rules and proportional allotment. The outcome is derived from ids, so it is repeatable but predictable. | Simplification. | By design. | Low |
| IPO-05 | The listing price is simulated from subscription, and listed IPO stocks are priced by the simulator. A listed stock is mapped to Yahoo as SYMBOL.NS, so if a fictional ticker equals a real NSE ticker, Yahoo would return that real company's price. | A fictional IPO stock could show a real company's price. | Check that seeded tickers are not real tickers, or mark IPO instruments as simulator-only. | Medium |
| IPO-06 | IPO status is a stored column updated by a 60-second job, so it can lag by up to a minute. Allotment and listing happen only while the server runs and catch up when it restarts. | Short delays after a date changes. | None needed for a demo. | Low |
| IPO-07 | No first-day price band on listing, and listed IPO stocks are not part of any index. | Listing-day moves are unrealistic. | Apply a listing-day band. | Low |

## Watchlists, alerts and notifications

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| USR-01 | Alerts are price-only, one-shot, and evaluated every 15 seconds on snapshots. No recurring, percentage, volume or news alerts. | Basic alerting only. | Extend alert types. | Low |
| USR-02 | Notifications exist only inside the app. No push, email, SMS or WebSocket. The client must poll. | Users miss events when the app is closed. | Email, then push or WebSocket. | Medium |
| USR-03 | Notifications and audit rows are never purged and grow forever. | Slow queries and large database after long use. | Retention job. | Low |
| USR-04 | Limits are fixed in code: 10 watchlists, 100 items each, 20 active alerts, 20 active SIPs. | Cannot be changed without a code edit. | Move into settings. | Info |
| USR-05 | No watchlist reordering, notes or sharing. | Basic feature set. | Add a position column. | Low |
| USR-06 | Search is a substring match with a simple ranking. No typo tolerance, and fund search covers only funds in your catalogue. | Misspelled searches return nothing. | Trigram or full-text search. | Low |

## Architecture and operations

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| ARC-01 | SQLite allows one writer at a time. Background jobs and requests share it, so short lock waits (5 seconds) or a database is locked error are possible under load. | Fine for a demo, not for many users. | PostgreSQL (the schema is designed for it). | Medium |
| ARC-02 | Migrations and queries have been tested only on SQLite. PostgreSQL behaviour is assumed, not verified. | A switch could expose type or constraint differences. | Run the full test suite against PostgreSQL. | High |
| ARC-03 | Background jobs run inside the web process (APScheduler). With more than one worker or server, every job runs once per process. Orders and alerts are protected by atomic claims, but SIP runs and the IPO life cycle have no cross-process lock, so duplicates are possible. | Cannot scale out safely as built. | A separate worker with a lock, or a queue. | High |
| ARC-04 | Jobs stop when the app stops. No price updates, limit-order matching or alerts happen while it is down. SIPs and IPO stages catch up on restart. | Limit orders and alerts can be late. | Run the worker as a service. | Medium |
| ARC-05 | Some state lives in memory and is lost on restart: the price status shown in /health, the price-provider cool-down and the NAV refresh throttle. | Minor behaviour resets after a restart. | Persist if needed. | Low |
| ARC-06 | API timestamps have no timezone marker. They are stored as UTC, but SQLite returns them without a zone, so values look like 2026-12-09T09:51:21 and a browser will read them as local time (5.5 hours off in India). | Wrong times on every screen that shows a date and time. | Timezone-aware column type that always returns UTC with a Z, or convert on the frontend. | High |
| ARC-07 | Business dates (SIP schedule, IPO stages, mutual fund logic) use the server's local date, while market hours use IST. | On a server running in UTC the date changes 5.5 hours off from Indian time. | Use IST dates everywhere or set the server timezone. | Medium |
| ARC-08 | Some requests make network calls: the first view of a fund fetches NAV history, and the first candle request fetches Yahoo history, with timeouts up to 15 seconds. | A first request can be slow. | Move to background jobs. | Medium |
| ARC-09 | No caching. The landing-page overview is recomputed from the database on every request, and movers and sectors are computed in Python over all instruments. | Fine for 28 instruments, not for thousands. | Short-lived cache and SQL aggregation. | Low |
| ARC-10 | Several list endpoints are not paginated: watchlists, alerts, SIPs, IPOs and holdings. | Large accounts would return big responses. | Add paging. | Low |
| ARC-11 | Tables and columns exist but no code uses them: positions, fno_contracts, fno_quotes, job_runs, instrument_details, Order.trigger_price_paise, and the SL, INTRADAY and NRML values. | Clutter, although they mark planned features. | Use or remove. | Low |
| ARC-12 | audit_logs is written for orders, funds and profile changes only, and no endpoint reads it. Logins, failed logins, IPO and mutual fund actions are not audited. job_runs is never written. | Weak audit trail. | Audit every sensitive action and add an admin viewer. | Medium |
| ARC-13 | Observability is limited to /health. No metrics, structured logs or error tracking. | Problems are hard to spot in production. | Logging, metrics and error tracking. | Medium |
| ARC-14 | No backups or restore procedure for the database file, and no Docker, CI or deployment configuration. | Data loss on disk failure, manual deploys. | Backup job, Dockerfile and a CI workflow. | Medium |
| ARC-15 | CORS allows localhost origins only by default. | Must be configured for any deployed frontend. | Set CORS_ORIGINS. | Low |

## Testing and verification

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| TST-01 | There are 155 automated tests, but code coverage has never been measured. | Unknown untested areas. | Run coverage and review gaps. | Low |
| TST-02 | Race protections (conditional updates and claims) are tested by logic, not by truly parallel requests. | A real race could still expose a bug. | Concurrency tests with threads. | Medium |
| TST-03 | Yahoo and mfapi.in were confirmed manually (live prices for all 28 symbols and 11 funds imported), but automated tests use fakes and sample responses. There are no contract tests. | A change in either service would show up only at run time. | Scheduled contract test against both APIs. | Medium |
| TST-04 | Not yet verified on a real trading day: limit orders against live moving prices, market-hours enforcement switched on, Yahoo behaviour under busy-hour load, and a SIP or IPO stage crossing a real date change. IPO and SIP date logic was tested with synthetic dates. | Behaviour on a live weekday is unobserved. | Run the app through a weekday session and note results. | Medium |
| TST-05 | No load or performance tests, no security testing (dependency audit, OWASP review) and no automated CI. | Unknown limits and risks. | Add basic load test, pip-audit and a CI workflow. | Medium |
| TST-06 | Tests use a faster password-hashing setting (4 rounds) than production (12). | Hashing cost is not exercised by tests. | None needed. | Info |

## Real-world and regulatory gaps

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| REG-01 | A real platform needs SEBI registration as a stockbroker with exchange membership, or a partnership with one. | Without it this cannot handle real orders. | Out of scope. Describe it in the report. | Critical |
| REG-02 | Real demat accounts need integration with a depository participant (CDSL or NSDL), with T+1 settlement. | Holdings here are not legal ownership. | Out of scope. | Critical |
| REG-03 | Real KYC needs DigiLocker, CKYC, e-sign and verification rules. | Mock KYC offers no identity assurance. | Out of scope. | Critical |
| REG-04 | Real money movement needs bank and UPI partners under RBI rules, ASBA blocking for IPOs, and settlement. | No real payment path. | Out of scope. | Critical |
| REG-05 | A risk management system is required: margin, exposure limits, circuit filters, mark-to-market and auto square-off. | None exist here beyond a funds check. | Out of scope. | Critical |
| REG-06 | Contract notes, statements and tax reports (P&L, short and long term capital gains). | Not produced. | Partly possible after TRD-01 and TRD-02. | High |
| REG-07 | Data protection: DPDP Act consent, retention and deletion, CERT-In incident reporting, cybersecurity audit and data residency. | Not addressed. | Out of scope. | High |
| REG-08 | Surveillance and anti-money-laundering monitoring, a grievance redressal process and investor disclosures. | Not present. | Out of scope. | High |
| REG-09 | Market data redistribution generally needs a licence from the exchange or an authorised vendor. A free Yahoo feed does not give that right. | Showing live quotes publicly would need licensed data. | Use a licensed vendor in a real product. | High |
| REG-10 | The app is a demonstration and does not give investment advice. The disclaimer currently appears only in the documentation, not in the API. | A user could mistake the demo for a real service. | Show a persistent demo banner in the frontend. | Medium |

## Project housekeeping

| ID | Limitation | Why it matters | Fix or mitigation | Severity |
|---|---|---|---|---|
| OPS-01 | The repository may still contain a duplicate backend/backend folder left over from copying zip files. | Confusing and can be committed by mistake. | Delete it and commit. | Low |
| OPS-02 | papertrade.db was committed in earlier commits and old copies remain in Git history. They contain only test accounts. | Harmless here, but never commit a database with real user data. | Optionally rewrite history. | Low |
| OPS-03 | docs/plan.pdf and the README checklist describe the original plan and are now out of date (for example F&O and the frontend are still pending). | Documents disagree with the code. | Update both after each phase. | Low |
| OPS-04 | The app does not validate its settings at startup (for example a missing or weak SECRET_KEY, or an unknown PRICE_PROVIDER). | Misconfiguration shows up late. | Settings validation on boot. | Low |

## Recommended fix order

**Priority 1: before or during the frontend.** These affect correctness of what the screens will show.

| Item | IDs | Effort | Needs a database migration |
|---|---|---|---|
| Timezone-aware timestamps in all API responses | ARC-06 | Small | No |
| Record price source on orders, and reject stale prices | TRD-07, TRD-08, DAT-04 | Small | Yes (0002) |
| Mark candle source, do not cache simulated history | DAT-07 | Small | Yes (0002) |
| Realized profit on sales | TRD-01 | Medium | Yes (0002) |
| Combined portfolio summary including mutual funds | MF-09, WAL-04 | Small | No |
| Order expiry at market close | TRD-04 | Small | No |
| Pin dependency versions | SEC-02 | Small | No |

One migration (0002) can cover the three database changes together.

**Priority 2: soon.**

| Item | IDs | Effort | Needs a database migration |
|---|---|---|---|
| Rate limiting and login lockout | AUTH-04, SEC-01 | Medium | No |
| Idempotency for funds and mutual fund purchases | WAL-01 | Medium | No |
| Password change and reset, email verification | AUTH-01, AUTH-02 | Medium | Maybe |
| Refuse to start with a weak secret key | AUTH-08, OPS-04 | Small | No |
| Reserve cash for pending buy limit orders | TRD-03 | Medium | No |
| Admin endpoints (IPOs, users, audit log) | AUTH-09, IPO-01, ARC-12 | Medium | No |
| Portfolio history snapshots | TRD-15 | Medium | Yes |
| Stop-loss orders | TRD-09 | Medium | No |

**Priority 3: later or optional.**

| Item | IDs | Effort | Needs a database migration |
|---|---|---|---|
| F&O with simulated option chain | SIM-05 | Large | No (tables exist) |
| PostgreSQL, separate worker, Docker and CI | ARC-01 to ARC-03, ARC-14 | Large | No |
| Intraday candles and a streaming price feed | DAT-02, DAT-06 | Large | Maybe |
| Company fundamentals | DAT-09 | Medium | No |
| Corporate actions | DAT-08 | Large | Yes |
| Email and push notifications | USR-02 | Medium | No |
| Longer mutual fund returns and richer fund data | MF-07, MF-08 | Medium | Maybe |

## Suggested wording for the project report

> This project is a simulation. It uses virtual money, mocked KYC, free market data from Yahoo Finance (unofficial and delayed) and mfapi.in, and fictional IPOs. It is not connected to any exchange, depository or bank. A production version would require SEBI-registered broker infrastructure, real KYC, regulated payment rails, licensed market data, a risk management system, rate limiting and two-factor authentication, PostgreSQL with a separate job worker, and a security and compliance audit. Within the simulation, the focus was correctness of money handling: an append-only wallet ledger, atomic order fills, idempotent order placement, and automated tests for every money path.
