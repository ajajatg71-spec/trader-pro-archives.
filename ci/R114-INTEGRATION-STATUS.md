# Trader Pro 2.0 — R114 integration status

Date: 2026-11-29

## Git safety boundary
- Dedicated branch: `ci/r114-institutional-ui`
- Branch base: R113 validation commit `5935b8a7e2803b43b2f8e9b4c0b9aa30d40aeae9`
- `main` was verified at `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6` and is not modified.
- R113 validation branch remains unchanged.
- No merge, deployment, Neon write, or broker order is performed.

## R114 frontend
- Institutional UI: 8 workspaces (Overview, Markets, Portfolio, Strategies, Risk Management, Execution, Backtesting, System Health).
- Frontend payload: 15 files, 96,872 uncompressed bytes.
- Transport archive SHA-256: `f013ae5a3fe487acff8ebb9db8e4a01d3fe64be4322b62ca2ce3fa353e8dd974`.
- Frontend was successfully built on GitHub Actions run #2.
- Run URL: https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46227476674
- TypeScript project check, Vite production build and artifact upload all succeeded.
- Artifact: `trader-pro-r114-frontend-dist` (89,072 bytes).

## Backend and PostgreSQL integration
- Backend delta adds authenticated, validated daily OHLCV history at `/api/market-data/ohlcv`.
- Response explicitly reports `execution: NONE` and `orders_created: 0`.
- HTTP tests cover valid OHLCV data, bad symbols and invalid limits.
- A separate PostgreSQL 16 / full regression workflow reconstructs the already validated R113 source, applies the R114 backend delta, imports the R114 frontend, runs PostgreSQL backup/restore integration, Python regression, TypeScript/Vite and Docker build.
- The one R113 frontend-contract test file is skipped in this R114 workflow because its expectations describe the superseded dashboard; R114 replacement contract tests cover the eight workspaces, authentication, no order/Live controls and explicit research-only backtesting.
- Local focused R114 tests: 6 passed. Previous complete R114 package regression snapshot: 1,070 passed, 12 skipped, 205 subtests passed. A rerun of the full suite in this local environment timed out, so the exact GitHub full workflow remains the authoritative pending check.

## Alpaca and safety boundaries
- Alpaca Paper API credentials are intentionally deferred; the frontend and PostgreSQL workflows need no Alpaca secrets.
- The Alpaca read-only smoke is a later step after the two Paper-only GitHub Actions secrets are configured.
- No orders are placed, altered or cancelled; Live trading remains prohibited.
- Neon Production is not written to; PostgreSQL validation uses an isolated GitHub Actions service.
