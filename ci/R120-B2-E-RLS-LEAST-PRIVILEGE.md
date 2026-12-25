# R120-B2-E — PostgreSQL FORCE RLS and least-privilege customer runtime

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: **VALIDATED ON ISOLATED POSTGRESQL 16 — CUSTOMER ROUTER REMAINS UNMOUNTED**

## Validation evidence

- GitHub Actions: [run 46336854906](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46336854906)
- Validated commit: `9cb9bcb2525b012b884aa004a3393ebfc9fa155c`.
- Result: **90 passed, 1 non-failing warning, 0 failed** in 14.84 seconds.
- Python 3.12 and PostgreSQL 16.16; full R120 migration chain reached `5e120b2e2026`.
- The migration test confirmed existing legacy NULL-scoped rows were preserved; no automatic owner assignment or data backfill occurred.
- The CI-only `trader_customer_runtime` login was provisioned and its role attributes verified.
- Static inventory: 276 source files, 67 route decorators, 13 router mounts, 23 SQLAlchemy model candidates, 315 external-sink candidates, 0 AST parse errors.
- Source-review artifact: `trader-pro-r120-source-inventory`, ID `15340251793`, SHA-256 `e3a693b7d72e2e55061e18286bce683665572d35fc04cfa2be3ef8e6a792ed3d`.

The one pytest warning is the existing Starlette TestClient deprecation concerning its use of `httpx`; it does not affect the passing assertions.

## Database boundary implemented

Migration `5e120b2e2026` applies both `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` to 14 tables:

- Identity and account roots: `users`, `trading_accounts`.
- Credential and private research: `broker_credentials`, `research_hypothesis_families`.
- Account trading records: `strategy_configs`, `orders`, `fills`, `account_snapshots`, `position_snapshots`, `strategy_proposals`, `risk_events`, `broker_event_inbox`, `reconciliation_runs`.
- Audit attribution: `audit_events`.

`user_sessions` is deliberately outside the customer-data role. Customer authentication and CSRF verification continue through a separate authenticated session factory; the restricted data role has no session-table privileges.

### Customer database role

`trader_customer_runtime` is created initially as NOLOGIN and is provisioned for CI with a one-run generated password. Its verified attributes are:

- LOGIN for the isolated integration test only;
- NOSUPERUSER, NOBYPASSRLS and NOINHERIT;
- not an owner/member of the protected table owner role;
- not a member of `trader_legacy_operator_runtime`;
- bounded statement and idle-in-transaction timeouts.

Privileges are intentionally narrow:
- `users`: SELECT only on `id`, `status`, `email_verified_at`.
- `trading_accounts`: SELECT only on the customer-safe identity/display fields; no provider account identifier.
- `orders`: SELECT only on the non-secret order view columns; no broker/client order IDs.
- `position_snapshots` and `account_snapshots`: SELECT.
- `research_hypothesis_families`: SELECT and INSERT, with an owner-only RLS policy.
- No SELECT/INSERT/UPDATE/DELETE access to broker credentials, sessions, strategy configs, fills, strategy proposals, risk events, broker event inbox, reconciliation, audit, system-safety or risk-control tables unless separately granted by a reviewed future migration.

The legacy/operator compatibility policy is bound to the separate `trader_legacy_operator_runtime` group. The migration/control-plane principal receives that group; the customer login does not.

## Transaction-local tenant context

`customer_rls.py` sets `app.user_id` and the optional `app.trading_account_id` through PostgreSQL `set_config(..., true)`, so the values are transaction-local.

The RLS tests use a single-connection pool to prove:
1. user A sees only account A rows;
2. a forged account B context does not reveal B's orders, positions or snapshots to A;
3. legacy NULL-account orders remain invisible to the customer role;
4. private research rows and inserts are owner-scoped;
5. after commit and pooled-connection reuse, the next request has no residual user/account context.

Application-level account resolution and SQL account predicates remain required. RLS is defence in depth, not a replacement for `AccountContext` checks.

## Scope limits — not a production release

- `routers/customer_api_v1.py` is conditionally included by the B2-F composition in `app.py`; the feature flag remains disabled by default.
- No production database URL, migration or role was changed. The run used an ephemeral GitHub Actions PostgreSQL 16 service only.
- The RLS role password generated in CI is ephemeral and masked; it is not a production secret.
- The separate authentication/data session-factory composition and persistent IP+user limiter wiring have been added and exercised in B2-F CI. Deployment-specific reverse-proxy cookie/origin checks, real secret delivery/rotation, hosted runtime smoke tests, monitoring/rollback and independent final IDOR review remain release tasks.
- No public signup, email-verification issuance, password recovery, order placement, broker credential access, broker call, Alpaca key, paper execution, Live mode, deployment, Neon Production or `main` change was performed.

## Follow-on gate

B2-E's isolated PostgreSQL RLS and least-privilege validation is complete. Before any private UI preview or route mount, complete the production composition review: inject the authenticated session factory and the restricted customer data factory separately; wire a persistent fail-closed limiter; verify the configured customer origin and reverse-proxy path behavior; then run the full customer API IDOR/CSRF tests using the restricted role through the real FastAPI app composition.

The customer API stays disabled by default until the deployment-specific follow-on gate passes.


## B2-F runtime composition result — 2026-11-30

- GitHub Actions: [run 46338952016](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46338952016).
- Validated commit: `6f1c3bcc35b39af994ead46c80fce899b843c5d8`.
- Result: **91 passed, 1 non-failing warning, 0 failed** on isolated PostgreSQL 16.
- The FastAPI composition is opt-in via `TRADER_CUSTOMER_API_ENABLED` (default off) and requires a distinct `TRADER_CUSTOMER_DATABASE_URL`; it refuses legacy-pool fallback and requires canonical HTTPS origin.
- The router receives the restricted customer data factory separately from the privileged authentication/session factory and persistent API limiter. Startup preflight verifies the runtime DB identity, forbidden role capabilities/memberships, FORCE RLS, expected policies and the restricted grant allowlist.
- HTTP tests exercised two synthetic owners, account/order/position/equity/research isolation, 404 IDOR behavior, CSRF, legacy NULL rows and pooled context reset.
- Inventory: 278 source files, 67 routes, 14 mount statements (customer API conditional), 23 model candidates, 315 external-sink candidates, 0 parse errors; artifact ID `15341073647`.
- This is not a production enablement: real secret provisioning, proxy/origin topology, monitoring, rollback and independent hosted IDOR review remain required. No deployment, Neon, broker or Live action occurred.
