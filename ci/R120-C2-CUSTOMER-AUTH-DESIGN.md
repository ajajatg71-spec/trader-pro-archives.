# R120-C2 — Customer HTTP authentication integration design

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: implemented and validated on isolated PostgreSQL 16 — GitHub Actions run 46330321941 succeeded on 2026-11-30

## Objective

Expose the R120-C1 PostgreSQL-backed customer session service through a dedicated customer-authentication boundary without replacing or weakening the existing installation/operator authentication domains.

This increment is not public signup and does not authorize customer trading endpoints. It is an authentication foundation only.

## Verified source findings

The reconstructed R119 source used by the passing R120 CI workflow was inspected, not inferred from the old UI:

- `app.py` creates `DB_ENGINE` and `DB_SESSION_FACTORY` only when `DATABASE_URL` is configured; the database composition root is therefore available for a customer-session dependency.
- The existing `routers/authentication.py` login authenticates against one installation-wide `APP_PASSWORD`, issues the legacy signed `sess` cookie, and uses the legacy `x-trader` header for write requests.
- The legacy `guard()` in `app.py` validates that cookie against file-backed global `ST["revoke_before"]`. It must not be silently changed to accept customer sessions.
- `routers/operator.py` has a separate out-of-band operator password + mandatory TOTP trust domain. It must remain isolated.
- The R120-B1 `users` table supports pending verification, active, suspended, deletion-pending and deleted states, normalized unique email, password hash and credential version.
- R120-C1 provides cross-worker persistent sessions, but currently no HTTP route or middleware consumes them.
- C2 pins `argon2-cffi==25.1.0` and requires an explicit canonical HTTPS `TRADER_CUSTOMER_ORIGIN`. A transactional email provider and customer signup/recovery flow are still absent.

## Required C2 boundary

1. Add a new customer-auth router and dependency; do not modify the semantics of the legacy operator/application guard.
2. Authenticate only users whose status is `active` and whose email is verified. Pending, suspended, deletion-pending and deleted users fail closed.
3. Use a memory-hard password hash (Argon2id) with explicit parameters and a rehash-on-login path. Never add plaintext password storage, reversible password encryption, or a fast unsalted hash.
4. Keep login rate limiting persistent and atomic in PostgreSQL, keyed by a privacy-preserving client identifier and normalized account identifier. Do not rely on process-local counters.
5. Issue a new opaque C1 session after successful authentication; rotate on login and privilege changes. Never accept a legacy `sess` token as a customer session.
6. Customer cookie policy: `Secure`, `HttpOnly`, `SameSite=Strict`, host-only scope, narrow `Path=/`, bounded Max-Age aligned with absolute expiry, and no caching of authentication responses.
7. For unsafe methods, use a per-session CSRF secret persisted only as a hash and compare the submitted header in constant time; also validate the exact configured Origin. Do not reuse the static legacy `x-trader: 1` header as CSRF protection.
8. Add customer `/me`, logout-current-session and logout-all-current-user endpoints. Logout-all must be scoped by the authenticated user ID.
9. Keep customer auth routes separate from portfolio, order, broker, strategy and operator routes until B2 ownership scoping is complete.
10. Require HTTPS using the existing explicit trusted-proxy boundary. Never infer HTTPS from an untrusted forwarded header.

## Dependency and deployment gates

- Add and pin a maintained Argon2id implementation only after compatibility and reproducible-install tests.
- Require a configured canonical customer Origin; fail closed if missing. No permissive wildcard CORS.
- Do not expose registration, password reset, email verification, or customer account provisioning until a real transactional email provider, one-time token storage, token expiry, resend throttling, anti-enumeration responses and recovery audit trail exist.
- No production database migration or deployment is part of this source-only branch validation.

## Implemented C2 boundary

- Dedicated `routers/customer_auth.py`, mounted by `app.py` only in the PostgreSQL-backed composition; the legacy application `guard()` and separate operator router are unchanged.
- Routes: `POST /api/customer-auth/login`, `GET /api/customer-auth/me`, `GET /api/customer-auth/csrf`, `POST /api/customer-auth/logout`, and `POST /api/customer-auth/logout-all`.
- Argon2id parameters: time cost 3, memory cost 65,536 KiB, parallelism 1, 32-byte hash and 16-byte salt; a successful login rehashes obsolete parameters and increments the credential version.
- Login requires an active account with a verified email. The session store also rechecks both predicates on every validation, so later suspension or email-unverification invalidates the session.
- Persistent throttling reuses `OrderRepository.reserve_user_auth_attempt` with three hashed keys (socket-peer IP 100/10 min, normalized account 10/10 min, IP+account 5/10 min). Errors in the throttle fail closed. An integration test proves the pair limit survives a new router instance.
- Cookie: `trader_customer_session`, `Secure`, `HttpOnly`, `SameSite=Strict`, host-only, path `/api/customer-auth`, max-age 43,200 seconds. Session idle lifetime is 30 minutes and the absolute maximum is 12 hours.
- CSRF token is random and returned only to the client; only its SHA-256 digest is persisted in `user_sessions.csrf_token_hash`. Unsafe requests require exact configured Origin, JSON content type and constant-time token comparison. The CSRF rotation route invalidates the previous token.
- Migration `2d120c2a2026` adds only the nullable digest field; existing sessions do not gain an implicit CSRF token.

## PostgreSQL 16 validation — complete

[GitHub Actions run 46330321941](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46330321941) completed with success on 2026-11-30. It applied the Alembic chain through `2d120c2a2026`, ran **36 tests successfully** (10 identity schema, 10 shared-session, 16 customer-auth tests), and generated a static inventory with 263 source files, 60 production route decorators, 13 router mounts, 23 SQLAlchemy model candidates, 308 external-sink candidates and zero parse errors. The review archive SHA-256 was independently recomputed and matched the artifact manifest.

Branch head at validation: `e2f0a3022edd7b5c7c1cd2aedeea49f5f9759653`. `main` remained at `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`.

## Acceptance coverage



- Active verified user can authenticate; all other account states fail closed.
- Correct password succeeds; incorrect password and nonexistent email have indistinguishable public error behavior.
- Argon2id hash parameters and rehash policy are asserted; no raw password appears in DB/logs.
- Persistent throttling is atomic under concurrent requests and fails closed if unavailable.
- Cookie flags, scope, lifetime and deletion attributes are exact.
- Missing, incorrect and cross-session CSRF tokens fail; valid CSRF token plus exact Origin succeeds.
- Cross-worker authentication and revocation work on isolated PostgreSQL 16.
- Logout affects only the caller's session; logout-all affects only that caller's sessions.
- Credential-version change invalidates every earlier session.
- Legacy application login and operator authentication regression tests remain green.
- No customer-auth dependency is mounted on trading or account-data routes before R120-B2 ownership coverage passes.

## Explicit non-goals

No public signup, no customer trading endpoint access, no broker credential entry, no Alpaca API keys, no broker calls, no orders, no Live mode, no Neon Production, no deployment, and no change to `main`.
