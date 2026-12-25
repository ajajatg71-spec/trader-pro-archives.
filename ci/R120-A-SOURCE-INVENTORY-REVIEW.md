# R120-A — source inventory and SaaS security review

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Reviewed source: checksum-pinned R119 reconstruction plus the R119 public Portfolio Lab payload
Inventory workflow: [R120-A run 46324492757](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46324492757)
Inventory artifact: `trader-pro-r120-source-inventory` (14-day retention)
Status: **SOURCE REVIEW COMPLETE — MULTI-TENANT SAAS NOT READY — NO APPLICATION PATCH APPLIED**

## 1. Reproducible evidence

The updated static scanner completed successfully after fixing the AST handling of annotated SQLAlchemy relationship fields. It excludes test trees from production route/model/sink findings and records router mounts separately.

| Measure | Result |
|---|---:|
| Python source files scanned | 255 |
| Production route decorators | 55 |
| SQLAlchemy model candidates | 19 |
| `include_router` / `add_api_route` mounts | 12 |
| Production external-sink candidates | 297 |
| Python parse errors | 0 |

The scanner is a locator, not a proof of authorization. It does not resolve every dependency graph, dynamically-created router, or runtime-generated route. The manual review below therefore takes precedence over marker counts.

## 2. Critical architectural finding

**The reconstructed R119 application is a single shared installation with one shared application password/session and one shared broker/state context. It is not a multi-user SaaS application.**

Evidence:

- `app.py:194-203`: a single `SKEY` is derived from the global `APP_PASSWORD` and `TOTP_SECRET`; `guard()` validates a signed cookie and a global `revoke_before` timestamp. It does not return a user principal, user ID, tenant ID, or account membership.
- `routers/authentication.py:43-82`: login validates the one configured application password and optional shared TOTP secret. The issued cookie contains only signed issue/expiry timestamps; it is not a per-user session identifier.
- `auth.py:21-29`: token payload is `iat.exp.signature`; no user/session identifier or server-side session row exists.
- `routers/authentication.py:86-96`: logout-all updates the shared JSON state file's `revoke_before` value.
- `services/state.py:26-66`: one `state.json` and one append-only `history.jsonl` are loaded and written for the whole application. There is no per-user namespace.
- `broker.py` imports one process-wide `BASE`, `KEY`, and `SECRET` from configuration; the broker adapter is not constructed from a customer-owned broker connection.
- No user/account identity model, email-verification flow, password-recovery flow, customer account lifecycle, or customer-specific MFA enrollment was found in the reconstructed source.

Consequently, a successful login currently means “the caller knows the installation-wide password”, not “the caller is authenticated as customer X”. Adding an `owner_user_id` column alone would not fix this: the application has no authenticated customer identity to derive it from, and execution/state services are also global.

## 3. Persistence inventory and tenant ownership

The 19 SQLAlchemy model candidates are in `db/models.py` (except the declarative Base):

| Table | Model | Current ownership assessment |
|---|---|---|
| `strategy_configs` | StrategyConfigRecord | Global configuration; no owner key |
| `orders` | OrderRecord | Global order ledger; no owner key |
| `fills` | FillRecord | Global fill ledger; FK only to orders |
| `account_snapshots` | AccountSnapshotRecord | One broker/account context; no owner key |
| `audit_events` | AuditEventRecord | Global audit stream; no owner key |
| `risk_events` | RiskEventRecord | Global risk stream; no owner key |
| `strategy_proposals` | StrategyProposalRecord | Global strategy proposal stream; no owner key |
| `position_snapshots` | PositionSnapshotRecord | Global broker position snapshots; no owner key |
| `risk_control_state` | RiskControlStateRecord | Singleton operational pause state |
| `broker_event_inbox` | BrokerEventRecord | Global broker event inbox; unique event ID |
| `reconciliation_runs` | ReconciliationRunRecord | Global reconciliation history |
| `system_safety_state` | SystemSafetyStateRecord | Singleton global trading safety state |
| `user_auth_attempts` | UserAuthAttemptRecord | Global client/IP throttle; not a user identity table |
| `user_totp_state` | UserTotpStateRecord | Singleton TOTP replay high-water mark, not per user |
| `operator_auth_attempts` | OperatorAuthAttemptRecord | Global operator throttle |
| `operator_totp_state` | OperatorTotpStateRecord | Singleton operator TOTP replay state |
| `research_hypothesis_families` | HypothesisFamilyRecord | Global research registry; no owner key |
| `corporate_action_revisions` | CorporateActionRevisionRecord | Shared market reference data; likely global by design |

The only declared foreign-key relationships found are `fills.order_id → orders.id` and `system_safety_state.last_reconciliation_run_id → reconciliation_runs.run_id`. No `owner_user_id`, `tenant_id`, or equivalent customer ownership column was found on the SQLAlchemy models.

The inventory also found that `UserAuthAttemptRecord` and `UserTotpStateRecord` are security-control state, not evidence of a customer identity subsystem.

## 4. Route and authorization assessment

The 55 production route decorators resolve into four groups:

1. **Shared installation/customer-facing routes:** account state/configuration, history, orders, portfolio, risk, analytics, strategy, market data, research and reconciliation. Most use the same `guard` dependency. That dependency authenticates the shared installation password, not a customer principal.
2. **Operator routes:** the operator router uses a separate out-of-band operator password plus TOTP and persistent throttling. Keep this trust domain separate from customer accounts.
3. **Authentication routes:** `GET /login` and `POST /api/login` are intentionally unauthenticated entry points for the one shared login.
4. **Public pages and liveness:** `/health`, `/portfolio-lab`, `/portfolio-lab/demo`, `/portfolio-lab/analyzer`, manifest/service-worker/icons and the login page. The Portfolio Lab demo is synthetic and its CSV analyzer remains browser-local; preserve that separation.

Important router prefixes omitted from the simple decorator path are:
- Research registry: `/api/research/registry` + `/families` → `/api/research/registry/families`.
- Operator: `/api/operator` + `/system-safety` → `/api/operator/system-safety`.

The protected routes expose shared account/portfolio state, shared strategy configuration, shared order actions and global risk/safety controls. There is no route-level customer owner scope to verify because there is no customer identity in the request context.

## 5. Execution and data-domain implications

A SaaS migration must not simply add user IDs to the current tables:

- The broker adapter is configured once from process environment. A tenant-aware design needs an explicit broker-connection/account identity and encrypted per-customer credentials or a clearly documented platform-managed account model.
- Order, fill, position, account snapshot, proposal, broker-event and reconciliation records must be linked to the correct broker account/tenant. Unique constraints and idempotency keys must be reviewed for tenant scope.
- `risk_control_state` and `system_safety_state` are currently singleton global controls. A multi-account design must decide whether safety state is per broker account, with a separate platform-wide emergency stop.
- Strategy settings, watchlists, targets, limits, pending proposals, imported Congress/13F state, history and backups currently live in one shared JSON state/history context. They must be separated or migrated to durable tenant-scoped persistence before customer accounts are enabled.
- Audit and risk events need a defined owner/account scope while retaining platform-wide operator audit capability.
- Corporate-action revisions can remain shared reference data if their read-only/public market-data semantics are preserved.
- Background broker event processing, reconciliation, exports, caches and any future websockets need tenant/account context carried end-to-end.

## 6. Session and web-security assessment

Existing positive controls to preserve:
- Secure, HttpOnly, SameSite=Strict session cookie attributes are set in `routers/authentication.py`.
- Login throttling is persisted and fail-closed when the repository is unavailable.
- TOTP replay state is consumed through a persistent monotonic counter.
- Operator credentials are separate and operator state-changing actions consume TOTP counters.
- HTTPS is required by the shared guard and operator authentication.

Gaps before SaaS:
- No customer user table or per-user password hash; the shared password is an installation secret.
- No opaque per-session ID, server-side session table, per-user session list, per-user revocation, credential version or session ownership.
- Logout-all relies on `state.json`, which is unsuitable for cross-replica transactional revocation.
- TOTP state is a singleton, not associated with a customer identity.
- No email verification, recovery token, password reset, customer disable/delete/export lifecycle or customer MFA recovery.
- The `x-trader: 1` check is a static header gate, not a cryptographically-bound per-request CSRF token. SameSite=Strict is useful defense-in-depth, but CSRF/Origin behavior still requires explicit tests.
- IP addresses are included in authentication/history messages; define minimization and retention before production.

## 7. R120-B implementation decision

Do **not** begin by mechanically adding `owner_user_id` to every table. The first implementation slice must establish the correct identity and broker-account boundary, otherwise tests would only prove an artificial database filter while the live broker and JSON state remain shared.

Recommended sequence:

**R120-B0 — identity and account-domain foundation (design + migration plan):**
1. Define `users`, verified identity, status, password hash and MFA enrollment state.
2. Define `broker_connections` / `trading_accounts` with immutable owner mapping and credential encryption envelope; no Alpaca keys are required for schema or CI tests.
3. Decide platform-wide versus per-account controls, including emergency stop semantics.
4. Classify each current table as tenant-owned, broker-account-owned, platform-global, or operator-only.
5. Define tenant-scoped uniqueness/idempotency and a backfill plan for the existing single shared account. Existing records must be assigned to an explicit legacy owner/account; never silently expose them to all new users.

**R120-B1 — database isolation primitives:**
1. Add ownership/account columns and foreign keys only after B0 decisions.
2. Add repository APIs that require a server-derived principal/account context; remove unscoped customer reads/writes.
3. Add PostgreSQL RLS only as defense-in-depth, with transaction-local principal context and explicit bypass restrictions for migration/operator jobs.
4. Add two-user negative tests for every customer-owned resource, including exports, event processing, reconciliation and broker-account selection.
5. Test tenant-scoped uniqueness, foreign-ID not-found behavior and concurrent writes.

**R120-C — shared sessions** can then persist opaque session records in PostgreSQL, bind each session to a user and credential version, and test rotation/logout-all across two app workers. R120-D account lifecycle follows after that foundation.

## 8. Explicit stop conditions

Until B0/B1 and C pass:
- Do not enable public registration or invite customers.
- Do not run multiple authenticated application replicas.
- Do not connect any customer-specific broker credentials.
- Do not enable customer live trading or alter the existing broker execution mode.
- Do not migrate or modify Neon Production.
- Do not merge this branch to `main`.

## 9. Scope and integrity

This review is read-only against the reconstructed R119 source. No application behavior, production database, broker configuration or deployment was changed. The only repository changes in R120 are the isolated inventory tooling, workflow evidence and review documentation.

Next action: implement **R120-B0 as a reviewed schema/domain design and migration plan**, then add a synthetic PostgreSQL two-user isolation test fixture before any production table migration. Keep all work on `ci/r120-saas-readiness`.
