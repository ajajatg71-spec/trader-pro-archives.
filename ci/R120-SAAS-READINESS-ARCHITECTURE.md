# Trader Pro 2.0 — R120 SaaS readiness architecture and security gate

Date: 2026-11-29
Branch: `ci/r120-saas-readiness`
Base: R119 validated branch, commit `3288433bb7e80e851e4b41d223914e201d0795d6`
Status: **ARCHITECTURE BASELINE RECORDED — R120 IDENTITY, TENANT ISOLATION AND RLS FOUNDATIONS IMPLEMENTED AND CI-VALIDATED IN ISOLATION — NOT DEPLOYED**

## 0. Executive decision

R120 establishes the production-readiness architecture and acceptance gates. It does not expose a public registration endpoint, change a production database, deploy infrastructure, configure billing, or enable broker execution.

The validated R115–R119 controls are carried forward as existing constraints:
- Atomic operator authentication attempt reservation in PostgreSQL.
- Persistent user login throttling, fail-closed when its store is unavailable.
- Persisted TOTP replay protection, consumed atomically before issuing a session.
- Environment preflight checks PostgreSQL DSN identity and minimum TOTP entropy.
- R119 public Portfolio Lab demo and browser-local CSV analysis.
- Existing runtime CI baseline: non-root container, read-only root filesystem, health check and persistent state volume.

## 1. Verified baseline and known limitations

### Existing security controls

The R115 audit and R119 validation record establish the controls listed above. The R119 full CI run is green on PostgreSQL 16, Python regression, TypeScript/Vite, JavaScript tests and Docker runtime smoke checks.

### Known limitation: session revocation

The current session cookie is signed from application/TOTP configuration. Global logout persists `revoke_before` in the mounted application state volume. The current Compose topology is single-instance. This is **not** a multi-replica session-revocation design.

**Gate:** do not horizontally scale authenticated application replicas until revocation state is stored in a shared transactional database or equivalent strongly consistent shared store and concurrency tests prove immediate cross-replica invalidation.

### Other items not yet evidenced as implemented

This repository's validated notes do not prove a complete customer SaaS lifecycle: public self-service registration, verified email, password recovery, account deletion/export, tenant isolation, billing/subscription lifecycle, abuse controls, or production observability. These must be designed and tested; do not assume they exist.

## 2. Target architecture decisions

### ADR-120-01 — tenant and ownership model

Use one customer identity per user account for the initial SaaS release. Every customer-owned row must have a non-null `owner_user_id` (or an explicit tenant identifier with a membership relation) and all reads/writes must be scoped server-side from the authenticated principal.

Rules:
1. Never accept the effective owner/tenant ID from an untrusted request body, query parameter or browser state.
2. Resolve principal from a validated session on the server, then inject it into service/repository operations.
3. Enforce ownership in repository queries and, where practical, PostgreSQL row-level security as defense in depth.
4. For updates/deletes, use owner-scoped predicates in the same SQL statement; do not fetch by object ID and authorize later.
5. Apply the same rules to exports, background jobs, websocket/event streams, caches, object storage keys and audit history.
6. Cross-tenant requests should not reveal object existence; return the same not-found behavior for foreign IDs.
7. The public synthetic Portfolio Lab demo remains anonymous and isolated from customer data. CSV parsing remains in-browser; no upload endpoint is introduced.

No multi-user organization/team workspace is included in the first release. If introduced later, it requires explicit tenant membership, roles and invitation lifecycle.

### ADR-120-02 — identity and session lifecycle

Preserve the validated persistent login throttle and TOTP replay protection. Before public registration:
- Add email verification with short-lived, single-use, hashed tokens.
- Add password recovery with short-lived, single-use, hashed tokens; recovery must revoke existing sessions.
- Add explicit account disable/suspension and deletion lifecycle.
- Use Argon2id (or a reviewed equivalent) for password hashes with versioned parameters and rehash-on-login.
- Keep MFA enrollment/recovery separate from login; recovery codes must be one-time, hashed at rest and shown only once.
- Use Secure, HttpOnly, SameSite cookies; enforce HTTPS and CSRF protection for state-changing cookie-authenticated requests.
- Rotate session identifiers after login, MFA completion and privilege changes.
- Persist session records/revocation in PostgreSQL (or a shared strongly consistent store), with session ID hash, user ID, created/last-seen/expiry/revocation timestamps and credential/session version. Never store bearer session secrets in plaintext.
- Global logout and credential changes must invalidate sessions across all replicas immediately.
- Define absolute and idle expiry; avoid indefinite sessions.
- Rate-limit registration, verification, recovery and MFA endpoints using persistent atomic counters. Do not rely on process-local dictionaries.

Do not weaken R115–R117 fail-closed behavior to improve availability.

### ADR-120-03 — authorization and operator separation

Customer roles for first release: `user` and `support_readonly` only if support access is actually required. Operator/admin credentials remain a separate trust domain from customer credentials.

- No customer endpoint may invoke operator-only actions.
- Support access is denied by default; if later approved, require time-bounded elevation, reason, MFA, audit event and read-only scope.
- No staff impersonation without a separate approved, audited design.
- Secrets, signing keys and MFA seeds must never be returned by APIs or written to logs.

### ADR-120-04 — data protection and privacy

Classify data before enabling signup:
- Identity/contact data: minimal collection, purpose and retention defined.
- Portfolio/imported data: customer-owned, private by default, tenant-scoped.
- Authentication/security events: minimize IP/user-agent retention; store keyed hashes where correlation is required and define expiry.
- Financial/broker credentials: encrypted with a managed key outside the database; never return after write; never include in logs, backups exports or analytics.
- Public demo data: synthetic only.

Required lifecycle controls: data export, account deletion with documented cascade/retention exceptions, retention schedules, privacy notice, consent/cookie review where applicable, breach response and backup expiry. Legal review is required for GDPR obligations and any financial-services claims.

### ADR-120-05 — secrets and configuration

- Production secrets must be injected from a managed secret store at runtime, never committed to Git, baked into images, placed in frontend bundles or printed by diagnostics.
- Separate dev, CI, staging and production credentials and signing keys.
- Rotation procedure must cover rollback, key versioning and session invalidation.
- CI uses synthetic disposable secrets only.
- Alpaca Paper keys are not part of R120; no real keys are present or required.
- Live trading remains disabled and requires a separate approval gate and risk review.

### ADR-120-06 — observability and operations

Structured logs must include request ID, route, status, latency and safe error class, but exclude passwords, cookies, authorization headers, TOTP values, API keys, raw imported CSV rows and full portfolio payloads.

Minimum production signals:
- request rate, latency percentiles and 4xx/5xx rates;
- authentication failures, throttling and MFA/recovery events;
- database pool saturation, migration state and query failures;
- worker queue age/failures (before background jobs are enabled);
- container restarts, CPU/memory/disk and health status;
- backup age, backup verification and restore drill result.

Alerting requires ownership, severity, runbooks and an escalation path. A health endpoint must not expose internal config, DB credentials, secret values or customer data.

### ADR-120-07 — deployment topology

Do not scale beyond one authenticated app instance until shared session/revocation semantics, rate-limit storage, job idempotency, cache isolation and migration coordination are proven.

Before production:
- TLS termination and trusted-proxy configuration are explicit.
- Database is private-network-only with least-privilege app/migration roles.
- Migrations are a controlled release step with backup/rollback plan; app startup must not race migrations across replicas.
- Backups are encrypted, off-host, retention-controlled and periodically restored into an isolated environment.
- Container remains non-root and read-only; writable paths are explicit volumes.
- Add dependency/image scanning, pinned action versions and an SBOM/provenance process.

## 3. Threat model and mandatory test cases

| Threat | Required control | Release evidence |
|---|---|---|
| IDOR / cross-user data leak | Server-derived owner scope; DB RLS defense in depth | Two-user matrix for every customer resource; foreign IDs return not-found |
| Session theft/replay | Secure cookie, rotation, expiry, server-side revocation | Replay, logout, password change and cross-replica revocation tests |
| CSRF | SameSite plus CSRF token/origin checks | State-changing cross-origin requests rejected |
| Credential stuffing | Atomic persistent rate limits, generic responses | Parallel login/recovery tests across app workers |
| TOTP replay | Existing persisted monotonic counter | Concurrent same-counter acceptance exactly once |
| Recovery-token replay | Hashed, one-time, expiring token | Concurrent reuse exactly one success |
| Secret leakage | Secret manager, redacted logs, response allowlists | Automated log/response/image scan |
| Tenant leakage via cache/jobs/files | Owner-scoped keys and job principal | Cross-user cache, export, storage and async-job tests |
| Database compromise | Least privilege, encryption, backup protection | Role grants audit and restore drill |
| Abuse / resource exhaustion | Per-account/IP limits and quotas | Load/abuse tests and bounded resource use |

## 4. R120 implementation work packages

R120 is split into reviewable sub-gates; do not combine all changes in one patch.

1. **R120-A — source reconstruction and inventory:** reconstruct the exact R119 source from checksum-pinned inputs; inventory all models, routes, repositories, session code, background jobs and external data sinks. Produce a route/resource ownership matrix.
2. **R120-B — tenant isolation:** add owner scoping to one resource family at a time; add two-user isolation tests and PostgreSQL RLS only after repository behavior is explicit.
3. **R120-C — shared session lifecycle:** design and implement DB-backed session/revocation; test concurrent rotation, logout-all and multi-worker behavior.
4. **R120-D — account lifecycle:** verified signup, recovery, account disable/delete/export, anti-abuse limits and audit trail.
5. **R120-E — operational readiness:** structured redacted logs, metrics, alerts, runbooks, secret injection and backup restore rehearsal.
6. **R120-F — release gate:** security review, privacy/legal review, threat-model test evidence, deployment rollback rehearsal and explicit owner approval.

Every sub-gate must have its own patch, targeted tests, full CI and immutable evidence. If source reconstruction or a baseline checksum fails, stop; do not patch an uncertain tree.

## 5. Acceptance criteria before any public production launch

- [ ] Route/resource inventory is complete and every private resource has an owner scope.
- [ ] Two-user negative authorization tests cover every resource and API path.
- [ ] Shared persistent sessions and revocation work across at least two app workers.
- [ ] CSRF, cookie flags, HTTPS/proxy and session expiry tests pass.
- [ ] Signup, verification, recovery, MFA enrollment/recovery and account deletion are tested end to end.
- [ ] Persistent rate limits are atomic across workers and fail closed.
- [ ] No secrets or personal/financial payloads appear in logs, errors, analytics or frontend assets.
- [ ] Database roles, RLS policies (if used), migrations and backup/restore have been independently reviewed.
- [ ] Observability dashboards, alerts and incident runbooks are operational.
- [ ] Security, GDPR/privacy and financial-promotion/compliance reviews are signed off.
- [ ] Separate approval exists for any broker integration; Live trading remains disabled by default.

## 6. Explicitly out of scope

- No merge to `main`.
- No Neon Production access or schema mutation.
- No public deployment, DNS change or customer signup opening.
- No billing provider connection or paid subscriptions.
- No Alpaca API key configuration, broker calls or orders.
- No Live trading.
- No claim that the system is currently production-ready or legally cleared.

## 7. Current implementation evidence and next gate — 2026-11-30

The original R120-A inventory and B2 implementation sequence has been executed on the isolated branch `ci/r120-saas-readiness`. The current evidence is:

- R120-B1 identity/account schema, C1 shared persisted sessions and C2 customer authentication were validated on PostgreSQL 16; the C2 trust domain remains separate from legacy/operator authentication.
- B2-A/B2-B/B2-C schema ownership, scoped repositories and owner-scoped research registry were validated on PostgreSQL 16. Historical NULL-scoped legacy data remains unassigned.
- B2-D isolated customer API was validated in [run 46334988298](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46334988298): 86 passed. The router includes bounded account/order/position/equity read views and owner-private research list/preregistration. It is not mounted in `app.py`.
- B2-E RLS/least-privilege was validated in [run 46336854906](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46336854906): **90 passed, 1 non-failing warning, 0 failed** on isolated PostgreSQL 16. Migration head is `5e120b2e2026`; 14 tables use FORCE RLS, a separate non-owner/non-superuser/non-BYPASSRLS/NOINHERIT customer runtime role has narrow grants, and transaction-local tenant context reset passed under pooled connection reuse.
- Latest B2-E validated commit: `9cb9bcb2525b012b884aa004a3393ebfc9fa155c`. The source inventory records 276 source files, 67 route decorators, 13 router mounts, 23 SQLAlchemy model candidates, 315 external-sink candidates and zero parse errors.

### Next release engineering gate

Do not mount the customer router yet. The next increment is the real application composition and private-preview gate:

1. Supply separate, explicitly named authentication/session and restricted customer-data session factories to the customer router.
2. Wire the persistent PostgreSQL-backed IP and user API limiter; it must fail closed.
3. Verify canonical HTTPS customer origin, trusted proxy handling and both narrowly scoped session-cookie paths through the actual reverse-proxy topology.
4. Run all customer route, IDOR, CSRF, revocation and RLS checks end-to-end through the real FastAPI composition using the restricted role.
5. Review observability, backup/restore, production role provisioning and rollback before any private preview.

Public signup, email-verification issuance, password recovery, billing, production deployment, Neon Production access, Alpaca keys, broker calls and Live trading remain disabled. No merge to `main` is authorized by these validation results.
