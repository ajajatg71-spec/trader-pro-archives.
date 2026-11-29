# Trader Pro 2.0 — R114 integration status

Date: 2026-11-29

## Git safety boundary
- Dedicated branch: `ci/r114-institutional-ui`
- Branch base: R113 validation commit `5935b8a7e2803b43b2f8e9b4c0b9aa30d40aeae9`
- `main` was verified at `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6` and is not modified.
- R113 validation branch is not modified by the R114 integration work.
- No merge, deployment, Neon write, or broker order is performed.

## R114 frontend payload
- Source: R114 institutional UI package, frontend subtree only.
- Files: 15.
- Uncompressed frontend file bytes: 96,872.
- Transport archive: `Trader-Pro-2.0-R114-frontend.tar.xz`
- SHA-256 verified locally: `f013ae5a3fe487acff8ebb9db8e4a01d3fe64be4322b62ca2ce3fa353e8dd974`
- The archive is stored as numbered Base64 chunks under `ci/r114-frontend-payload/`.
- CI verifies the SHA-256 before extraction and then runs TypeScript typecheck and the Vite production build.

## R114 workspaces
Overview, Markets, Portfolio, Strategies, Risk Management, Execution (read-only), Backtesting (explicit research action), and System Health.

## Validation evidence and remaining work
- Local Python regression snapshot: 1,070 passed, 12 skipped, 205 subtests passed.
- Focused frontend/backend contract tests: 37 passed.
- Python compileall passed.
- TypeScript/TSX syntax transpilation passed.
- Full TypeScript typecheck and Vite production build were not verified in the local environment; the GitHub Actions workflow is intended to perform those checks.
- This payload is the frontend subtree only. It does not replace the full backend/source archive. Backend integration and PostgreSQL validation against the exact R114 backend package remain separate work.
- Alpaca Paper API credentials are intentionally deferred. The frontend CI needs no Alpaca secrets. The Alpaca read-only smoke is a later step after the two Paper-only GitHub Actions secrets are configured.
