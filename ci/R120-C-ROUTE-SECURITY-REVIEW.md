# R120-C — Route authentication boundary review

Date: 2026-11-30
Branch: ci/r120-saas-readiness
Reviewed source: reconstructed source package emitted by successful R120 run #114
Inventory: 67 route candidates, 15 router mounts, 285 source files, 0 parse errors.

## Scope and method

This is a first-pass manual classification of the 67 statically discovered FastAPI route candidates. It is not a penetration test and does not certify every route handler, injected service, reverse-proxy rule, or deployment host. The inventory labels are intentionally retained as MANUAL_REVIEW_REQUIRED.

## Route classes observed

| Route class | Routes | Observed boundary | Decision |
|---|---:|---|---|
| Customer data API v1 | 7 | Persisted customer session dependency, server-derived owner/account context, transaction-local RLS context, separate least-privilege PostgreSQL pool; account resolver narrows to Alpaca Paper | Suitable for isolated preproduction only; feature flag remains off by default |
| Customer authentication | 5 | Dedicated customer login/session endpoints; exact HTTPS Origin, secure cookies, CSRF, persistent throttling and session revocation | Keep separate from legacy app login; validate reverse proxy and cookie scope before public exposure |
| Operator safety | 2 | Separate Basic credential + TOTP, persistent atomic throttling and replay counter; unavailable if PostgreSQL/operator secrets are absent | Operator-only; never expose through customer-facing host |
| Legacy authenticated API/UI | 42 | Shared installation APP_PASSWORD signed cookie; HTTPS required; non-GET requests require x-trader anti-CSRF header | Not a tenant identity boundary; do not treat as customer SaaS API |
| Public/static/entry pages | 11 | Includes health, login entry, Portfolio Lab public demo pages and static PWA assets | Confirm each endpoint exposes no account/customer data; expected public surface only |

Counts are a coarse route classification from the discovered paths and source wiring; they do not imply all endpoints in a class have identical response sensitivity.

## Positive controls confirmed in source

- Legacy application guard checks HTTPS, a signed session cookie, APP_PASSWORD availability and a request header for non-GET requests.
- Operator controls use an independent identity and TOTP replay protection, not the ordinary application password.
- Customer API routes use a separate authenticated principal and data-session factory; the data pool is checked at startup for the exact non-owner runtime role, FORCE RLS, required policies and denied table/column grants.
- Customer-facing account resolution explicitly requires broker=alpaca and environment=paper.
- The customer API route allowlist is covered by the R120 HTTP smoke test; the seven allowed path/method pairs contain no order placement, cancellation or operator transition route.
- Public Portfolio Lab routes are distinct from the authenticated trading dashboard routes.

## Required deployment constraints / findings

1. **Do not expose the legacy installation API as the customer tenant API.** Its APP_PASSWORD cookie authenticates an installation-wide user, not a per-customer principal. Keep legacy routes on an operator-only host/network or add an explicit deployment mode that does not mount them on the customer host.
2. Keep the operator router off the customer-facing host. The code has a separate operator identity, but network exposure should also be restricted at the deployment boundary.
3. Keep TRADER_CUSTOMER_API_ENABLED false until the customer host, trusted proxy CIDRs, cookie domain/path, HTTPS termination, origin policy, CORS and rate-limit persistence are reviewed in a real isolated deployment.
4. The 317 external sink candidates, 23 SQLAlchemy model candidates and 67 route candidates still require a deeper file-by-file review. Static candidate counts are not vulnerability counts.
5. The standalone two-tenant HTTP probe now passes in R120 run #121: each synthetic user sees its own account and private research family, while foreign account and order identifiers return 404. The B2-F integration contract additionally exercises scoped orders, positions and equity history, RLS pool reuse, private research and CSRF. This validates the customer API allowlist, not every one of the 67 application routes or all 317 external-sink candidates.

## Release gate

R120 run #121 is green: full Alembic chain to `6f120b3a2026`, the runtime and deployment preflights, the two-tenant HTTP probe and 114 targeted tests passed (one non-blocking Starlette/httpx deprecation warning). The source inventory still marks 67 route candidates, 23 model candidates and 317 external-sink candidates for manual review; zero AST parse errors is not a security certification. The two-tenant proof applies to the dedicated customer API scope, not to the legacy shared-password surface.

This review does **not** authorize production deployment, public signup, customer API activation, Neon changes, or any broker order. Remaining gates are account lifecycle (verification/recovery/export/deletion), deployed observability and secret rotation, a real hosted reverse-proxy/cookie/origin test, independent review of routes/models/sinks, privacy/legal review and rollback approval. Keep the feature flag off by default.
