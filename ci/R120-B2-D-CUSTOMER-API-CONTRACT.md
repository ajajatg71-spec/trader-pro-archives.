# R120-B2-D — Customer API boundary contract

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: isolated API and B2-E database isolation foundations validated; customer trading-data routes remain intentionally unmounted

## Goal

Add a separate customer API namespace that uses the C2 persisted customer session and server-resolved account context. This API must not inherit the installation-wide legacy `guard()`, `sess` cookie, or `x-trader` header. The legacy and operator routes remain separate trust domains.

## Authentication dependency prerequisite

C2 currently defines its customer principal dependency inside `create_customer_auth_router`. B2-D must extract one reusable, fail-closed dependency factory (or an equivalent shared module) used by both the customer-auth router and the new customer API router. Do not copy/paste a weaker second cookie parser.

The shared dependency must preserve:
- canonical HTTPS `TRADER_CUSTOMER_ORIGIN` requirement;
- HTTPS transport validation via trusted-proxy logic;
- host-only Secure, HttpOnly, SameSite=Strict customer cookie;
- persistent session lookup and credential-version/status/verified-email checks;
- sliding idle timeout and hard absolute expiry;
- opaque principal fields sourced only from the persisted session, never request JSON;
- generic 401 for missing/invalid/revoked sessions and fail-closed 503 on session-store failure.

Unsafe methods must share the same Origin + JSON content type + session-bound CSRF digest verification as C2. Do not create a second CSRF format or weaken origin comparison.

## Route proposal

Prefix: `/api/customer/v1`.

Validated isolated API surface (still unmounted pending production composition and release review):
- `GET /accounts`: only accounts where `owner_user_id = principal.user_id` and status is active; return Paper accounts only.
- `GET /accounts/{account_id}`: resolve through `resolve_account_context`; generic 404 for nonexistent, inactive, or another user's account.
- `GET /accounts/{account_id}/orders`: only account-scoped non-secret fields; bounded pagination; no raw broker payload or execution credentials.
- `GET /accounts/{account_id}/positions`: only account-scoped position snapshots; do not query the process-global broker or in-memory `ST`.
- `GET /accounts/{account_id}/equity-history`: only account-scoped snapshots with bounded time range and result count.
- `GET /research/families`: private families from `OwnedHypothesisRegistry.list_for_owner`; never the legacy global registry.
- `POST /research/families`: private preregistration with owner derived from the session; require CSRF and same-origin JSON.

The first customer release must not include order placement, approval, rejection, cancellation, rebalance, strategy execution, strategy configuration mutation, pause/kill-switch control, broker credential management, or reconciliation. Those operations need separate risk/authorization and idempotency design.

## Mandatory service rules

1. Resolve the principal only from C2 persisted session state.
2. Resolve `trading_account_id` using (requested account, principal user, active status); never accept `owner_user_id` from client input.
3. Pass immutable `AccountContext` into every account repository. The account predicate belongs in the SQL statement for every query and mutation, not only in a route precheck.
4. Customer endpoints do not call the legacy global broker adapter, process-global strategy/config state, or unscoped repositories.
5. Preserve generic not-found behavior to prevent account/resource ID enumeration.
6. Apply per-user and per-IP rate quotas to list/search endpoints; hard cap page size and date windows. Avoid unbounded full-history and research scans.
7. Explicit response schemas with field allowlists. Never serialize password hashes, session tokens, CSRF digests, encrypted credential envelopes, raw provider payloads, operator diagnostics, or other tenants' audit data.
8. Reads must not mutate strategy, risk, account, execution, or global safety state. Writes in the first release are limited to research preregistration.
9. Customer research family retrieval and preregistration use `OwnedHypothesisRegistry` only. The legacy registry remains `owner_user_id IS NULL` and operator/legacy only.
10. No browser-facing API route is added to `app.py` until the post-B2-E production composition and release review has passed. The router is built and validated in isolation, but stays unmounted and feature-disabled.

## B2-D test gate

- Unauthenticated, expired, revoked, suspended and unverified customer sessions rejected.
- Customer cookie cannot satisfy legacy/operator routes; legacy cookies/headers cannot satisfy customer routes.
- Every unsafe method rejects missing Origin, wrong Origin, non-JSON, missing CSRF, wrong CSRF and stale CSRF.
- A cannot enumerate B's account, orders, positions, equity snapshots or research families.
- Every query is tested with two accounts and a NULL legacy row.
- Customer list endpoints enforce pagination, time windows and persistent rate limits.
- Response contract tests prove no secrets or global/operator fields serialize.
- Verify zero customer API code paths can invoke broker SDK / global `ST` / order submission.
- PostgreSQL 16 migration + integration tests; test multiple application workers and pooled DB sessions.

## Release boundary

B2-D produces a separate route/service layer. B2-E RLS and least-privilege enforcement, transaction-local context reset and the synthetic two-user PostgreSQL test gate are now validated in isolation. All customer data routes nevertheless remain unmounted until production composition injects separate authentication and restricted data factories, wires the persistent fail-closed limiter, verifies reverse-proxy/origin behavior, and completes end-to-end IDOR review. No public signup, production deploy, Neon Production access, Alpaca keys, broker calls, or Live mode are part of this increment.


## Implementation and validation result — 2026-11-30

**Status: isolated customer API v1 router implemented and validated on PostgreSQL 16; intentionally not mounted in production app.**

- GitHub Actions: [run 46334988298](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46334988298)
- Validated commit: `a6779d87e51a2bfdf309a3af18873e192b131994`.
- The complete R120 test gate passed: **86 passed, 1 warning, 0 failed** on Python 3.12 and PostgreSQL 16.
- Full migration chain through `4c120c2c2026` passed, including retention of pre-existing NULL-scoped legacy data.
- The static inventory found 273 source files, 67 route decorators (including the isolated, unmounted customer router), 13 router mounts, 23 SQLAlchemy model candidates, 313 external-sink candidates, and 0 parse errors.
- Source review artifact: `trader-pro-r120-source-inventory`, ID `15339258653`.

### Implemented

- Shared C2 customer auth/CSRF helpers extracted to `customer_sessions.py`; both routers use the same persisted-session validation and exact-origin/HTTPS checks.
- C2 retains its original `trader_customer_session` cookie scoped to `/api/customer-auth`. Login also issues `trader_customer_api_session` scoped narrowly to `/api/customer`; both contain the same opaque token and authenticate against the same persisted session row. Logout and logout-all clear both cookies and revoke the persisted session(s). This avoids widening the legacy-facing C2 cookie path across every `/api` route.
- `routers/customer_api_v1.py` defines `/api/customer/v1`: active Alpaca Paper account list/detail, scoped order/position snapshots, bounded 90-day equity history, private owner-scoped research-family list, and CSRF-protected private preregistration.
- Every account resource first resolves a server-side immutable `AccountContext` from the persisted principal and active account ownership. The resource SQL uses the resulting account key; foreign, inactive, malformed and nonexistent account IDs collapse to generic 404.
- Responses use explicit allowlists and do not serialize client/broker order identifiers or credential material. No broker adapter or process-global trading state is imported.
- API throttling is injected and fail-closed: persistent limiter must supply both IP and user buckets; missing limiter, blank client IP, or limiter error returns 503. Reads are bounded and equity history is capped at 90 days.
- Tests prove that the two cookie trust paths are not interchangeable, foreign/inactive accounts return the same not-found response, order/position/equity rows for other users and NULL legacy rows are invisible, secrets are excluded from order responses, private research registration uses the authenticated owner, CSRF/origin are enforced, and the router is disabled by default and only conditionally mounted by the explicit B2-F opt-in gate.

### Important scope limit

The customer router is now included by a conditional B2-F composition gate but remains disabled by default. When explicitly enabled it requires a dedicated `TRADER_CUSTOMER_DATABASE_URL`, canonical HTTPS `TRADER_CUSTOMER_ORIGIN`, separate restricted data/session factory, and the existing persistent IP+user limiter. The CI tests validate the isolated HTTP/router composition with those separate factories; this does not authorize a hosted deployment or public customer access. Reverse-proxy cookie/origin behavior, real secret delivery/rotation, hosted runtime smoke tests and final independent IDOR review remain.

No customer write route for orders, strategies, execution, reconciliation, broker credentials, account risk controls, or kill switches exists in this router. No public signup, production deployment, Neon Production access, Alpaca keys, broker calls, or Live mode are involved.

### Remaining warning

The one non-failing test warning is the existing Starlette TestClient deprecation about using `httpx`; it does not affect the 86 passing assertions. It should be addressed during dependency-stack maintenance.

## B2-E database isolation result — 2026-11-30

- GitHub Actions: [run 46336854906](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46336854906)
- Commit: `9cb9bcb2525b012b884aa004a3393ebfc9fa155c`; migration head: `5e120b2e2026`.
- Result: **90 passed, 1 non-failing warning, 0 failed** on isolated PostgreSQL 16.
- FORCE RLS is enabled on 14 identity/account/trading/audit tables.
- A dedicated non-owner, non-superuser, non-BYPASSRLS, NOINHERIT customer runtime role has only column/table grants required by the isolated API. It has no user-session, broker credential, global strategy/risk/execution or operator-state privileges.
- Tests verify owner-only account visibility, denial for a forged account context, exclusion of legacy NULL-account rows, private research owner checks, denied cross-owner inserts and transaction-local context reset across pooled-connection reuse.
- Migration preserves historical NULL-scoped legacy data; no guessed customer assignment is performed.

### Remaining before route mount

The API router is still not imported or mounted by production `app.py`. Do not enable it until:
1. the real FastAPI composition supplies the privileged authentication/session factory and restricted customer data factory separately;
2. the persistent IP+user API limiter is wired and fails closed;
3. canonical HTTPS customer-origin and reverse-proxy cookie paths are checked in the actual deployment topology;
4. end-to-end customer API/IDOR/CSRF tests run through that composition using the restricted runtime role.

No production, Neon, broker or Live action was performed.


## B2-F customer runtime composition — 2026-11-30

- GitHub Actions: [run 46338952016](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46338952016).
- Validated commit: `6f1c3bcc35b39af994ead46c80fce899b843c5d8`.
- Result: **91 passed, 1 non-failing warning, 0 failed** on isolated PostgreSQL 16.
- `app.py` now has an explicit, disabled-by-default `TRADER_CUSTOMER_API_ENABLED` gate. Opt-in requires a distinct `TRADER_CUSTOMER_DATABASE_URL` and canonical HTTPS customer origin; there is no fallback to the legacy data pool.
- The customer data factory uses the restricted `trader_customer_runtime` login; persisted auth/session/CSRF and persistent IP+user throttling use the separate control-plane factory.
- Runtime startup preflight checks role identity/attributes, membership, RLS policy presence, FORCE RLS, and allowed/forbidden table and column privileges.
- FastAPI HTTP integration tests with synthetic users A/B passed account/order/position/equity/private-research isolation, generic foreign-account 404, CSRF, legacy NULL-row exclusion and pooled-connection context reset.
- Inventory: 278 source files, 67 routes, 14 mount statements (customer API conditional), 23 model candidates, 315 external-sink candidates, 0 parse errors; artifact ID `15341073647`.
- The customer API remains disabled by default; no hosted deployment or production secret/origin/proxy validation was performed.
