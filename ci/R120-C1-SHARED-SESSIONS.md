# R120-C1 — PostgreSQL-backed customer sessions

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: PostgreSQL 16 CI validated — GitHub Actions run 46328370684 succeeded on 2026-11-30

## Scope

This increment introduces session persistence primitives only. It does not replace the existing installation-wide login, expose signup, change FastAPI route guards, or enable multi-tenant requests.

## Data model

Migration `1c120c1a2026` adds `user_sessions`:

- UUID session row ID and FK to `users.id`.
- SHA-256 digest of a 256-bit random opaque bearer token; the raw token is returned once and never stored.
- Captured `credential_version`, invalidated whenever the user's credential version changes.
- Created/last-seen timestamps, sliding idle expiry and hard absolute expiry.
- `revoked_at` and bounded `revoke_reason`.
- Indexes for user/revocation lookup and absolute-expiry cleanup.

The session cookie itself is intentionally not wired in this phase. The future HTTP integration must use Secure, HttpOnly, SameSite=Strict, rotate on authentication/privilege changes, and use CSRF protection that is not a static shared header.

## Service behavior

`session_store.py` exposes transaction-owned functions:
- `create_session`: re-reads the user from the database, requires active status, generates a cryptographically random token and stores only its digest.
- `authenticate_session`: validates the digest, expiry, revocation, active user status and current credential version. A conditional database UPDATE rechecks those predicates and refreshes the idle expiry without exceeding the absolute expiry.
- `revoke_session`: revokes only the matching session owned by the supplied user ID.
- `revoke_all_user_sessions`: revokes all active sessions for exactly one user.

The service never commits internally; the route/composition layer owns transaction boundaries. A committed revocation from one worker is visible to the next validation performed by another worker using PostgreSQL READ COMMITTED semantics.

## Validation

Synthetic tests cover:
1. Raw token is not stored; only a 64-character digest is persisted.
2. Session created in one DB session can be authenticated in another.
3. Revocation committed by worker A is rejected by worker B on its next request.
4. Logout-all affects all sessions for user A but not user B.
5. Idle expiry slides forward but is capped at absolute expiry.
6. Idle expiry fails closed.
7. Credential-version change invalidates existing sessions.
8. Suspended users cannot keep sessions.
9. One user cannot revoke another user's session.
10. Absolute expiry is a hard upper bound.

The test fixture uses the isolated PostgreSQL 16 service in CI when `DATABASE_URL` is set, and SQLite only for fast local development. It does not drop the disposable CI schema between tests.

Final CI evidence: [R120-A/B1/C1 PostgreSQL 16 workflow run](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46328370684) — success. The run applied the complete Alembic chain through `1c120c1a2026`, verified the four identity/session tables and credential-column constraints, ran the B1/C1 tests, and generated the source inventory with 0 parse errors. Inventory counts: 260 source files, 55 production route decorators, 12 router mounts, 23 SQLAlchemy model candidates, and 297 external-sink candidates.

## Important limits

- This does not claim that a request already executing at the instant of revocation is cancelled. It guarantees that subsequent session validations after the revocation transaction commits fail.
- The current service writes the session row during validation to refresh idle expiry. Load testing and a bounded touch cadence are required before public launch.
- Expired/revoked session cleanup is a separate scheduled maintenance task; it must not affect validation correctness.
- No application endpoint or middleware consumes these sessions yet. R120-C2 will integrate the service behind an explicit customer-auth dependency while leaving operator and legacy login trust domains separate.
- No customer broker credentials, Alpaca API keys, broker calls, trading orders, Neon Production or Live mode are involved.
