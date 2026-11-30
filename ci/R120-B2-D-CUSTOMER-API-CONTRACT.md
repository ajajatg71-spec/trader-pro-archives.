# R120-B2-D — Customer API boundary contract

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: design gate only; no customer trading-data routes mounted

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

Initial read-only surface (after B2-E release gate):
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
10. No browser-facing API route is added to `app.py` until B2-E has passed. A router may be built and tested in isolation, but it stays unmounted and feature-disabled.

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

B2-D produces a separate route/service layer, but all customer data routes remain unmounted until B2-E verifies PostgreSQL row-level security or equivalent least-privilege enforcement, pool/session context isolation, and end-to-end IDOR tests. No public signup, production deploy, Neon Production access, Alpaca keys, broker calls, or Live mode are part of B2-D.
