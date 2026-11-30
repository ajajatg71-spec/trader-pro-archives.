# R120-B2-D — Customer API boundary and release gate

Status: design and isolation contract; B2-D API and B2-E RLS foundations are validated in isolation. No customer-facing route is mounted.

## Validation baseline

- B2-A/B2-B/B2-C migrations and targeted tests passed on isolated PostgreSQL 16.
- B2-C validation: [GitHub Actions run 46333610836](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46333610836), validated source commit `85229403ff42cadcfe14eadd35494af0e80f422f`.
- 76 targeted tests passed; the chain reached Alembic revision `4c120c2c2026`.
- Branch remains `ci/r120-saas-readiness`; `main` remains unchanged.

## Boundary rules

1. New customer endpoints live only under `/api/customer/v1`. Existing `/api/customer-auth/*` remains the identity/session boundary.
2. Every request obtains its principal exclusively from the validated customer session. Never accept user IDs, owner IDs, actor IDs, broker account IDs or tenant IDs from request bodies, query strings, headers or cookies as authorization evidence.
3. A trading-account route resolves `trading_account_id` using both the supplied opaque account identifier and the session principal's `user_id`, plus `status='active'`. Unknown, foreign and inactive accounts return the same non-enumerating 404.
4. The resolver returns an immutable server-created context. Repository methods accept that context, not a caller-provided owner string. Every read, update and delete includes the account scope in its SQL predicate; child records are checked through the same account scope.
5. The private research registry uses only `owner_user_id = principal.user_id`. The legacy research registry sees only `owner_user_id IS NULL`. Neither registry may fall back to the other namespace.
6. Customer routers do not import or call the process-global broker, global strategy configuration, legacy portfolio singleton, operator reconciliation or diagnostic services.
7. Customer cookie authentication never grants access to legacy/operator routes. Existing global routes remain behind their current operator trust boundary; do not broaden them by adding the customer session as an accepted credential.
8. No order placement, cancellation, execution, broker credential management, strategy mutation, risk override or reconciliation endpoint is part of the first customer API increment.

## Initial endpoint allowlist

The first mounted customer increment may contain only:
- `GET /api/customer/v1/accounts`: list active accounts owned by the authenticated principal.
- `GET /api/customer/v1/accounts/{account_id}`: fetch one active owned account.
- `GET /api/customer/v1/research/families`: list only the authenticated owner's private research families.

Do not expose account balances, positions, fills, orders, strategy state, broker status, audit streams or reconciliation results until each family has a separately reviewed data classification, query scope and test matrix.

## Required tests before mounting

- No cookie, invalid cookie, revoked session, expired session, suspended user and unverified user are denied.
- User A cannot list, read or infer User B's account or research family; foreign and nonexistent IDs produce the same 404.
- Account ownership is checked on every request, not just at login or router construction.
- A child row associated with Account B cannot be read or mutated using Account A context.
- User ID, owner ID and account ID supplied in body/query/header cannot override the session-derived principal/context.
- Customer cookie cannot access legacy account, order, portfolio, strategy, risk, execution, reconciliation, operator or diagnostic routes.
- Private research list/get cannot see legacy NULL-owner rows or another owner's rows; legacy operator list cannot see private owner rows.
- Concurrent revocation is enforced on the next request.
- CSRF, exact HTTPS Origin, JSON content type, cookie flags and configured canonical customer origin remain enforced for unsafe requests.
- Test against PostgreSQL 16; SQLite unit tests alone are insufficient for the release gate.

## Release gate

B2-D is not complete until the route allowlist, dependency wiring, OpenAPI exposure, reverse-proxy path handling and all negative IDOR tests are validated in isolated PostgreSQL CI. B2-E has now validated FORCE ROW LEVEL SECURITY, a least-privilege customer runtime role, and pooled-connection transaction-context reset on PostgreSQL 16. The remaining release gate is production wiring and end-to-end testing through the real application composition.

## Explicit non-goals

No public signup, email verification issuance, password recovery, public trading, broker calls, Alpaca API keys, paper execution, live mode, deployment, Neon production changes or `main` changes.


## B2-D/B2-E validation addendum — 2026-11-30

- B2-D customer API implementation: [PostgreSQL 16 run 46334988298](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46334988298), 86 passed.
- B2-E RLS/least-privilege validation: [PostgreSQL 16 run 46336854906](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46336854906), **90 passed, 1 warning, 0 failed**.
- Validated B2-E commit: `9cb9bcb2525b012b884aa004a3393ebfc9fa155c`; Alembic head `5e120b2e2026`.
- The isolated router includes the bounded account/research read views and CSRF-protected private preregistration. The router is not mounted in the production FastAPI application.
- The restricted database role is not a table owner, superuser, RLS bypass role or member of the legacy operator group. Sensitive identity, broker, session, order and operational columns/tables remain outside its grants.
- The customer data RLS context is transaction-local. Two-user and pooled-connection tests pass.
- Production persistent API limiter wiring, separate auth/data session-factory composition, origin/proxy path verification and real app-composition IDOR testing remain release gates. No customer route may be mounted before they pass.
