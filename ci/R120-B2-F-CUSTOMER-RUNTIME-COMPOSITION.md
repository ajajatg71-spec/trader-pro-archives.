# R120-B2-F — Customer runtime composition and end-to-end isolation

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Validated commit: `6f1c3bcc35b39af994ead46c80fce899b843c5d8`
GitHub Actions: [run 46338952016](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46338952016)

## Result

**PASS — 91 passed, 1 non-failing warning, 0 failed** on isolated PostgreSQL 16 / Python 3.12. The complete identity, sessions, customer auth, ownership, repository, private research, B2-D API, B2-E RLS and B2-F runtime test set ran in one job. The Alembic chain completed through `5e120b2e2026`.

Inventory: 278 source files, 67 route decorators, 14 router-mount statements (one is guarded by the B2-F opt-in), 23 SQLAlchemy model candidates, 315 external-sink candidates and 0 parse errors. Evidence artifact: `trader-pro-r120-source-inventory`, ID `15341073647`.

## Runtime composition

The application now has an explicit, fail-closed customer API composition gate:

- `TRADER_CUSTOMER_API_ENABLED` is disabled by default. Only an explicit true value opts in.
- Opt-in requires a distinct `TRADER_CUSTOMER_DATABASE_URL`; startup refuses to fall back to the legacy application pool.
- The configured customer origin must pass the existing canonical HTTPS origin validation.
- The customer data plane uses `CUSTOMER_DATA_SESSION_FACTORY` connected as `trader_customer_runtime`.
- Customer authentication, persisted sessions, CSRF verification and persistent per-IP/per-user API throttling use the separate privileged control-plane factory and the existing authentication throttle repository.
- Runtime engine preflight checks the actual database role, forbids superuser/BYPASSRLS/INHERIT/replication and role memberships, requires FORCE RLS and the expected policies, checks the narrow table/column grants and forbidden write privileges, then disposes the engine on failure.
- The API router is included only within this conditional composition. Default configuration does not expose customer routes.

## HTTP and database isolation tests

The B2-F integration test creates synthetic users A and B, active Alpaca Paper accounts, scoped and legacy NULL rows, and private research records in the ephemeral PostgreSQL service. It exercises the real FastAPI customer router using separate authentication and restricted data session factories.

Assertions cover:
- A sees only A's account/order/position/equity/research data; B's account resolves to generic 404.
- B sees only B's records when the same restricted engine/pool is reused after A's request.
- Legacy NULL-account rows and another user's rows stay hidden.
- Response allowlists exclude sensitive broker/client identifiers.
- CSRF-protected private research preregistration succeeds with the correct token and rejects an incorrect token.
- The restricted role cannot read sessions, broker credentials, strategy configuration or global risk-control state.

The CI role password is ephemeral and masked. The test did not use any real customer data, Neon database, Alpaca key or broker endpoint.

## Release boundary

B2-F validates the isolated route composition and the distinct auth/data factory contract; it does **not** authorize a production release. The flag remains off by default. Before enabling it in any hosted environment, complete a deployment-specific review of:
1. actual secret delivery and rotation for the restricted database login;
2. reverse-proxy HTTPS detection, trusted proxy configuration, canonical origin and Secure cookie behavior;
3. production database provisioning and grants (the CI provisioner/password are not reusable);
4. monitoring, fail-closed limiter behavior under database outage, rate-limit policy and operational rollback;
5. final application startup smoke tests in the intended hosting topology and an independent review of route inventory/IDOR paths.

No public signup, email-verification issuance, password recovery, order execution, strategy mutation, broker credential management, reconciliation, production deployment, Neon Production access, Alpaca keys, broker calls, paper execution, Live mode or `main` change was performed.

## B2-G follow-up and current release boundary

B2-G has now been applied and validated in [R120 run #121](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46350103839). Its deployment preflight requires explicit opt-in, a canonical HTTPS origin, a PostgreSQL customer DSN using the exact `trader_customer_runtime` login, a separate password and narrowly specified trusted-proxy CIDRs. The CI smoke confirmed the configuration gate and real PostgreSQL role/RLS startup checks.

The run also executed the standalone two-tenant HTTP probe successfully and completed the R120 suite with 114 passed, one non-blocking warning and zero failures. Full evidence and remaining gates are recorded in [the R120 architecture status](R120-SAAS-READINESS-ARCHITECTURE.md) and [the B2-G report](R120-B2-G-DEPLOYMENT-PREFLIGHT.md).

B2-G validates code-level configuration and isolated PostgreSQL composition; it does not validate the actual hosted proxy, production secret delivery/rotation, DNS/TLS, monitoring, legal review or rollback. The customer API feature flag therefore remains disabled by default. The next engineering work is R120-D account lifecycle, followed by R120-E operational readiness and R120-F independent release review.
