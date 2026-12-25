# R120-C2 — Customer authentication implementation and validation

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: implemented and validated on isolated PostgreSQL 16

## Delivered implementation

The C2 customer authentication boundary is mounted as a separate FastAPI router when the PostgreSQL session factory exists. It does not replace the legacy installation login, and does not change the separate operator-password + TOTP trust domain.

Endpoints:
- `POST /api/customer-auth/login`
- `GET /api/customer-auth/me`
- `GET /api/customer-auth/csrf`
- `POST /api/customer-auth/logout`
- `POST /api/customer-auth/logout-all`

## Security controls

- Password verification uses pinned `argon2-cffi==25.1.0` with Argon2id parameters (time cost 3, memory cost 65,536 KiB, parallelism 1, 32-byte hash and 16-byte salt). On successful login, outdated hashes are rehashed and the credential version is incremented.
- Only users with `status == active` and a non-null `email_verified_at` can log in or continue a session. The shared session store rechecks those properties on every authentication.
- Unknown accounts and incorrect passwords produce the same public 401 response.
- Persistent throttling reuses `OrderRepository.reserve_user_auth_attempt` and stores only SHA-256 client-key digests. The IP, normalized-account, and IP+account buckets are respectively 100, 10 and 5 attempts per 10 minutes. A missing or failing throttle dependency rejects login closed.
- The cookie is host-only, `Secure`, `HttpOnly`, `SameSite=Strict`, scoped to `/api/customer-auth`, and has a 12-hour maximum age. Session inactivity expiry is 30 minutes; absolute expiry is 12 hours.
- The CSRF secret is generated per session and returned to the authenticated client, but only its SHA-256 digest is persisted in `user_sessions.csrf_token_hash`. Unsafe methods require exact configured HTTPS Origin, JSON content type and constant-time token comparison. CSRF rotation invalidates the previous token.
- HTTPS uses the project's existing trusted-proxy logic. Customer authentication fails closed if `TRADER_CUSTOMER_ORIGIN` is missing or is not a canonical HTTPS origin.
- The application-wide `guard()`, legacy `sess` cookie, legacy `x-trader` header and operator TOTP router retain their prior behavior.

## Validation evidence

GitHub Actions run [46330321941](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46330321941) completed successfully on 2026-11-30.

The run reconstructed the source, installed the additive C2 payload, applied the complete Alembic chain on isolated PostgreSQL 16 through revision `2d120c2a2026`, validated schema invariants, compiled the changed modules, and passed **36 tests**:
- 10 R120-B1 identity/schema tests
- 10 R120-C1 shared-session tests
- 16 R120-C2 customer-auth tests, including a real repository throttle test across two router instances

The run also generated the static inventory:
- 263 source files
- 60 production route decorators
- 13 router mounts
- 23 SQLAlchemy model candidates
- 308 external-sink candidates
- 0 AST parse errors

The uploaded source-review archive SHA-256 was independently recomputed and matched its artifact manifest.

## Limits and next gates

C2 does not create customer accounts. There is still no configured transactional email provider, email-verification issuance flow, password-reset/recovery workflow, or self-service signup. Only already-provisioned active and verified identities can authenticate, and only after the canonical customer Origin is configured. No public registration is exposed.

The customer-auth router does not protect portfolio, trading-account, credential, strategy or order data yet. R120-B2 ownership scoping and a route-by-route authorization matrix must pass before any customer data or trading route is connected to this identity. The interface must remain in a private/controlled validation mode until then.

No production migration or deployment, Neon Production, Alpaca keys, broker calls, trading orders, Live mode, or changes to `main` were performed.

Validated branch head: `e2f0a3022edd7b5c7c1cd2aedeea49f5f9759653`
`main` remained unchanged at `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`.
