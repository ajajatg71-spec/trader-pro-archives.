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
- Live API smoke runs only in the PostgreSQL 18 matrix lane and only when the GitHub Actions repository secret `MASSIVE_API_KEY` exists.

## Database / safety
- Alembic revision: `a120c0ffee01`, after `9f120e3a2026`.
- No migration has been run against Neon. The migration is exercised only by isolated PostgreSQL CI.
- No changes to `main`, no PR merge, no live trading or broker orders.
- The provider adapter does not fabricate FX data or delisting settlement prices. These remain sourced inputs with explicit availability.

## Evidence
- Local targeted regression set: **72 passed**.
- GitHub Actions run `47008677339` was started for the tenant-scoped R205 payload and PostgreSQL 16/18/19 matrix; its result must be read from Actions before calling the increment CI-validated.
- The live Massive API smoke result is conditional on the repository secret being configured; deterministic adapter tests do not claim a live vendor response.