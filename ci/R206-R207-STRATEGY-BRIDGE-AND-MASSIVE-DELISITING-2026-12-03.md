# R206–R207 — Strategy bridge, Massive delisted reference and validation

Date: 2026-12-03

## Delivery

R206 adds `research_v1/backtesting/continuous_strategy_bridge.py` and a dedicated test suite. It routes the existing strategy catalogue into the R205 continuous ledger without replacing or mutating the legacy `simulate_portfolio` implementation.

The bridge preserves the research execution chronology:
- session events are applied at the session boundary;
- previous-close strategy intents are executed at the next session open;
- exits are processed before entries so sale proceeds can be reused;
- FX quotes are passed to the existing point-in-time ledger validation;
- positions are marked at the close;
- strategy intents and the absolute bar cursor are sealed into the restart checkpoint;
- point-in-time fundamentals use the existing historical availability alignment helper.

The bridge rejects unsynchronized/naive bars, out-of-universe intents, missing held-position marks and invalid cursor transitions. It has no broker or order-submission path.

R207 adds `MassiveHistoricalClient.delisted_snapshot(as_of=...)`. It exposes inactive ticker records and sourced `delisted_utc`, identifiers, currency and exchange metadata. It deliberately does not infer a delisting return, settlement price or historical index membership.

## CI evidence

GitHub Actions run `47050895129` completed successfully on PostgreSQL 16, 18 and 19:
- R205/R206/R207 continuous portfolio and provider validation: 76 passed in each PostgreSQL lane.
- Full Alembic chain: success in all three lanes.
- Tenant FORCE RLS, policies/grants and backup/restore validation: success in all three lanes.
- No failed steps.

Run: https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47050895129

## Live Massive connector checks and plan limits

The connected Massive API was queried directly during this increment:
- Stock splits for AAPL returned historical execution dates and split ratios.
- AAPL dividend records returned declaration, ex-dividend, record and pay dates, cash amount and currency.
- The ticker reference endpoint returned date-scoped active and inactive ticker records, including `delisted_utc` for inactive names.

The current connected Massive plan did **not** entitle the requested US-equity aggregate OHLCV history endpoint or historical forex tick endpoint. Daily EUR/USD aggregate bars were available, but daily bars are not a substitute for fresh intraday FX quotes under the portfolio ledger's strict freshness contract; the tested hourly query returned no records. No unavailable data has been fabricated or silently substituted.

Therefore Massive is currently verified for ticker reference and corporate-action metadata, but not verified as the complete price/FX feed for institutional backtests on this plan. A plan with the required entitlements or a separately licensed OHLCV/FX provider is still needed.

## Remaining integration boundary

The new bridge is a tested callable research entry point. The legacy `simulate_portfolio` remains unchanged; the default application/API backtest route has not yet been switched to the continuous engine. Before calling the overall backtest pipeline production-ready, route the intended workflow through this bridge, wire an entitled OHLCV and sufficiently granular FX source, and supply independently sourced index membership events and delisting settlements.

No Neon migration or write was performed. No Alpaca Paper or Live order was submitted. `main` was not modified and PR #1 was not merged.
