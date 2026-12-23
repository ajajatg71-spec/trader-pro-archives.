# Trader Pro 2.0 — global progress baseline and five-track continuation
Date: 23 December 2026

## Corrected global progress baseline

The project-wide progress baseline remains **82%**, as previously reported by the project workstream. The 55% figure stated in a prior assistant response was incorrect: it was an unsupported reset based on the R238 release-gate snapshot, not a reassessment of the full 12-phase Trader Pro 2.0 roadmap. No completed phase or prior increment is being removed or discounted.

The 82% is a project delivery estimate (code and feature scope), not a claim that the system is deployed, externally connected, or production-certified. Release readiness is tracked separately.

## Preserved project evidence

The supplied R120/R647 reconstructed source archive contains:
- FastAPI backend and modular routers/services, PostgreSQL models and Alembic migrations.
- Quantitative, portfolio, risk and strategy services.
- Execution lifecycle, durable order intent, pause/kill-switch, reconciliation and broker event components.
- Backtesting and walk-forward research modules.
- React/TypeScript customer PWA source, service worker, manifest and responsive dashboard increments.
- Operational, resilience, risk and release reports through R120/R238.
- Prior local reports of hundreds of passing Python tests; these historical results are not relabelled as current CI evidence.

## Five workstreams — continue from existing code, no restart

### 1. R238 broker-event integration
Preserve the account-bound intake, order binding, idempotency, business quarantine, transactional enqueue, authenticated Paper stream adapter and lease-fenced per-account sync patches already prepared. Do not duplicate the focused local suite. The remaining work is integration into the canonical reconstructed-source pipeline and closure of the PostgreSQL release gates. Keep PR #4 draft until those gates are evidenced.

### 2. Execution Engine
Continue from existing order lifecycle, durable submission intent, atomic pause gate, idempotency, uncertain-submission recovery and reconciliation. The priority is to close the integration gaps between order approval, broker adapter, event intake and account-scoped ledger projection. Do not create a second execution path and do not route customer orders through the legacy global reconciler.

### 3. Strategy Engine
Preserve existing strategy service, quantitative signals, strategy registry/research manifests and risk sizing. Complete the end-to-end contract from strategy evaluation to a proposal with provenance, then risk authorization. Strategy selection/activation must remain explicit and must not silently authorize capital allocation or order submission.

### 4. Backtesting / research
Preserve existing backtest, realistic execution-cost, walk-forward and portfolio diagnostics. Consolidate common order/fill/fee/dividend/corporate-action assumptions with the ledger and execution model; surface in-sample versus out-of-sample results and data provenance. Do not rerun historical suites unless a changed contract requires it.

### 5. SaaS interface / operations
Preserve React/TypeScript PWA and existing authenticated read-only dashboard. Complete reproducible frontend dependency installation/lockfile, typecheck/build, API contract alignment, and operational observability. Keep trading mutations out of the customer UI until separate authorization, TOTP, audit and server-side risk gates are complete.

## Work rules
- Audit existing source and reports before modifying; never recreate already delivered work.
- Prefer implementation and integration over repetitive validation.
- Run only targeted tests when a changed contract requires them, then the relevant release gate.
- Keep all historical versions and branches intact for later fusion; do not overwrite preserved source archives.
- PostgreSQL 16/18/19 evidence is required for R238 release closure; no claim of pass until a hosted run is present.
- Alpaca Paper only. No Live order path, no real-money flow.
- Google Cloud budget ceiling: 0 €/month. No deployment, KMS activation or paid resource creation.
- No remote Neon migration or production mutation.

## Current release posture
R238 PR #4 remains open, draft and unmerged. Local focused R238 evidence (78 passed, 4 subtests) is preserved as local evidence only. Hosted CI, live PostgreSQL migration, two-account RLS, stale-lease runtime behavior and R238-specific 50-delivery concurrency remain unverified. These are release gates, not grounds to reset the project-wide feature progress percentage.
