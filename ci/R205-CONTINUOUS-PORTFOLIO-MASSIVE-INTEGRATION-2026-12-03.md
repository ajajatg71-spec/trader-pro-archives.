# R205 — Continuous portfolio, Massive history and durable checkpoints
Date: 2026-12-03

## Delivery scope
R205 adds a provider adapter and a restartable portfolio boundary on top of the existing R203 multi-currency ledger and R202 point-in-time contracts. It does not replace or reimplement R76–R94.

### Five workstreams delivered together
1. **Corporate actions:** the continuous engine applies the existing ledger's split-before-dividend session processing and stable event-id idempotency. Massive dividends normalize using the vendor declaration date with conservative next-UTC-day availability. Massive split records deliberately require a separately verified announcement timestamp; execution date is not misrepresented as announcement availability.
2. **FX and cash:** the existing R203 native-currency cash ledger, direct-pair FX funding, freshness checks, conversion fees and base-currency mark-to-market are exposed through the engine session boundary. No implicit inverse/cross-rate or stale FX fallback is introduced.
3. **Historical universe and delistings:** the Massive adapter retrieves date-scoped active and inactive US-stock ticker reference data with pagination. Historical snapshots are labelled retrospective reconstructions, not proof of intraday publication time. Universe transitions continue through the existing point-in-time membership contract; a held delisted position still requires a sourced settlement record.
4. **Combined lifecycle:** the R204 lifecycle test exercises split, dividend, foreign-currency funding, point-in-time universe removal, sourced settlement, FX valuation, idempotent fill replay and restart in one deterministic scenario.
5. **Persistence and restart:** a SQLAlchemy checkpoint repository adds atomic revision compare-and-swap, stable state hashes, monotonic decision cursors, idempotent saves and restore. The new checkpoint table is scoped by owner user and trading account, protected by PostgreSQL FORCE RLS, and has separate customer and legacy-operator policies.

## Massive adapter
Uses current Massive Stocks REST endpoints:
- `/v3/reference/tickers` for date-scoped point-in-time US stock membership.
- `/stocks/v1/splits` and `/stocks/v1/dividends` for current corporate-action schemas.
- API key is read only from `MASSIVE_API_KEY`; it is never stored in source.
- Pagination is restricted to the Massive API host to prevent forwarding the API key to an arbitrary `next_url`.
- The adapter reads `MASSIVE_API_KEY` from its runtime environment; no key is embedded in the repository. This CI run used deterministic mocked HTTP responses and did **not** make a live Massive request, so live account connectivity and plan entitlements remain unverified.

## Database / safety
- Alembic revision: `a120c0ffee01`, after `9f120e3a2026`.
- No migration has been run against Neon. The migration is exercised only by isolated PostgreSQL CI.
- The existing `simulate_portfolio` legacy entry point has not yet been replaced or wired to this new session engine. R205 provides the event/ledger/restart boundary; strategy-intent generation still needs a controlled bridge into it before this can be called the sole production portfolio simulator.
- The Massive adapter currently supplies point-in-time ticker reference data and corporate actions. Historical OHLCV bars and FX market data remain separate provider inputs; no missing data is synthesized.
- No changes to `main`, no PR merge, no live trading or broker orders.
- The provider adapter does not fabricate FX data or delisting settlement prices. These remain sourced inputs with explicit availability.

## Evidence
- Local targeted regression set: **72 passed**.
- GitHub Actions run `47010778636`: **SUCCESS** on PostgreSQL 16, 18 and 19. R205 tests, Alembic full-chain migration, tenant FORCE RLS/policies/grants and backup/restore verification all passed in each lane.
- The deterministic adapter tests passed; a live Massive API request was not part of this CI run.

## R210 — API backtest route integration verified (4 December 2026)

The R205-era limitation above stating that the strategy bridge still needed integration into the API backtest route is superseded by the R210 integration now present on `ci/r120-saas-readiness`.

Evidence: [R120 run 47255478343](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47255478343), commit `11b0ed54ec57ed001678906d7efc92c5c3d17fb5`.
- The workflow step `Integrate continuous portfolio bridge into the API backtest route (R210)` completed successfully in the PostgreSQL 16, 18 and 19 jobs.
- After the full Alembic migration and restore gates, the R210 API contract suite reported **11 passed** in each lane.
- All three workflow jobs completed successfully. PostgreSQL 19 is an experimental compatibility canary, not a production database target.
- The API contract is exercised against disposable CI databases. This does not prove a hosted API deployment, live Massive connectivity, paper-broker execution or production monitoring.

The remaining independent gates are unchanged: real historical data provenance and entitlements; market-quality calibration; full execution and partial-fill modelling; physical holdout isolation on a future deployment host; authenticated Paper smoke testing; and deployment/security review. No broker order, Neon migration or production deployment is authorized or evidenced by this run.

