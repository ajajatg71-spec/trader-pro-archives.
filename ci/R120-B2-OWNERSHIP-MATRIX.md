# R120-B2 — Ownership and route-isolation matrix

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: B2-A/B2-B/B2-C/B2-D/B2-E isolated schema, repository, API and RLS foundations validated on PostgreSQL 16 (90 tests passed); customer API remains unmounted pending production composition and release review

## 1. Purpose and security decision

R120-C2 authenticates an individual user. It does **not** make the legacy trading data multi-tenant. The reconstructed R119 source still contains one process-wide broker adapter, process-wide strategy/configuration state, global history, and persisted trading tables without customer ownership columns.

Therefore, the C2 cookie must not be accepted as authorization for any pre-existing portfolio, order, strategy, risk, account, reconciliation, or history route. A customer session identifies a user; a separately validated trading-account context must authorize each data operation.

This review covers the 60 route decorators and 23 SQLAlchemy model candidates in the final C2 inventory. Static counts are inventory signals, not proof of ownership safety.

## 2. Route policy matrix

The table describes the **future policy**, not a claim that the routes are already customer-enabled. Until the relevant B2 repository and ownership tests pass, legacy guards remain the only accepted authorization for legacy routes.

| Route family | Current routes | Future policy |
|---|---|---|
| Customer identity | `/api/customer-auth/login`, `/me`, `/csrf`, `/logout`, `/logout-all` | C2 customer session only; no trading-data authority |
| Static public assets | `/manifest.webmanifest`, `/sw.js`, `/offline.html`, `/icon-192.png`, `/icon-512.png` | Public; static assets only |
| Public health | `/health` | Public liveness only; no broker, tenant, database or secret details |
| Public Portfolio Lab | `/portfolio-lab`, `/portfolio-lab/demo`, `/portfolio-lab/analyzer` | Public only while fixed static HTML/demo data remain independent of private account state |
| Shared market-data/research candidates | `/api/market-data/ohlcv`; `/api/research/candles/analysis`; `/api/research/strategies/catalog`; `/api/research/strategies/{kind}/dry-run`; `/api/research/strategies/scoreboard`; `/api/research/portfolio-strategies/{kind}/backtest`; `/api/research/portfolio-strategies/scoreboard`; `/api/research/portfolio-strategies/{kind}/dry-run` | Stateless/shared data; may be available to verified customers only after quotas, abuse limits, and cost controls. They must not read another account's positions, risk limits, or private state |
| Market-data operations | `/api/market-data/providers` | Operator/operations only; provider health and configuration is not a customer feature |
| Shared news candidate | `/api/news` | Potential customer feature after rate limiting; no account data; normalize symbols and cap work |
| Legacy login trust domain | `/login`, `POST /api/login`, `POST /api/logout`, `POST /api/logout_all` | Legacy installation/operator authentication only; never interchangeable with C2 customer cookies |
| Legacy dashboard and configuration | `/`, `/api/state`, `POST /api/config`, `POST /api/follow`, `POST /api/congress` | Operator/legacy domain until re-designed as explicit per-user/per-account resources; current implementation reads/writes process-wide broker and `ST` state |
| Account/portfolio analytics | `/api/equity`, `/api/decisions`, `/api/opportunities`, `/api/calendar`, `/api/compare`, `/api/backtest`, `/api/performance`, `/api/tax`, `/api/risk` | Account-scoped; no C2-only access. Each query and mutation must be constrained by the authorized `trading_account_id` |
| Strategy and signal | `/api/signals`, `POST /api/strategy/run`, `POST /api/strategy` | Account-scoped because held positions, strategy configuration, risk limits, execution state and/or persisted proposals are currently global |
| Orders and execution | `/api/orders`, `POST /api/plan`, `/api/rebalance`, `/api/approve/{oid}`, `/api/reject/{oid}`, `/api/cancel/{oid}`, `/api/pause` | Highest-risk account-scoped group. Requires account authorization inside the same transaction as list, approve, reject, cancel, pause and persistence operations. Never authorize by order ID alone |
| History | `/api/history` | Account-scoped for customer activity. Platform/operator audit events remain a separate privileged stream |
| Research registry | `/api/research/registry/families` POST and GET (router prefix plus `/families`) | Private by default to the creating user. List and result mutations must filter by owner. A deliberate publish/share capability would be a separate feature |
| Reconciliation | `POST /api/reconciliation/run` | Platform/operator-only while it is wired to one global broker and system safety state. Future per-account reconciliation must accept only a server-validated account context |
| Database diagnostics | `/api/system/database` | Operator/operations only |
| Detailed broker health | `/api/health` under analytics | Operator-only; it exposes broker status, mode, pause and process diagnostics |
| Operator safety | Actual prefix is `/api/operator/system-safety` for GET and POST | Separate operator password + TOTP domain only; never a customer route |

### Explicit default-deny rule

All 60 route decorators remain in one of these states: public by narrow static/liveness exception; shared research candidate subject to quota; legacy/operator-only; or account/user scoped but not customer-enabled. A route is not customer-safe merely because it has `Depends(guard)`: that dependency checks the installation-wide legacy session, not a C2 principal or an account owner.

## 3. Current schema ownership findings

### Already owned

| Table | Current ownership | B2 action |
|---|---|---|
| `users` | Primary key is the customer identity | Keep as identity root; no client-supplied user ID may override the session principal |
| `trading_accounts` | `owner_user_id` FK to `users.id` | Use as the only account-ownership authority; enforce owner immutability and active account state |
| `broker_credentials` | `trading_account_id` FK, one row per account | Access only after account ownership check; encryption/key management is a separate credential-service gate |
| `user_sessions` | `user_id` FK to `users.id` | Keep session ownership; never use a session token as account ownership |

### Customer/account records that lacked account scope in the R119 baseline

B2-A adds nullable ownership keys and restrictive foreign keys for these records. That is a schema foundation only: existing rows remain NULL, and no customer route or repository is switched to these columns until B2-B verifies every query and mutation.

| Table | Current gap | Required B2 scope |
|---|---|---|
| `orders` | No `trading_account_id`; order IDs are currently looked up independently of a user | Add account FK; all order readers/writers require account predicate. Approve/reject/cancel must verify ownership atomically |
| `fills` | References only `orders.id` | Add account scope or a composite FK through the order; prevent cross-account child linkage |
| `account_snapshots` | No account key | Add account FK and account/time index |
| `position_snapshots` | No account key | Add account FK and account/time/symbol index |
| `strategy_proposals` | No account key | Add account FK; every proposal lifecycle operation must be scoped |
| `strategy_configs` | Global unique strategy name/configuration | B2-A adds nullable account FK and lookup index but deliberately retains the old global unique name constraint as a safe compatibility restriction. Only a later reviewed migration may relax it to `(trading_account_id, name)` after checking all dependencies. |
| `risk_events` | No account key | Add account FK for account risk events; retain global operational events in a separate platform stream |
| `broker_event_inbox` | Broker event IDs and order identifiers are not tenant-scoped | Add account FK; event idempotency and correlation must be scoped to that account |
| `reconciliation_runs` | One global reconciliation namespace | Add account FK and account-scoped run identity for customer reconciliation |
| `audit_events` | Mixed platform and trading audit stream, no actor/account scope | B2-A adds nullable `actor_user_id` and `trading_account_id`; keep platform/operator events privileged and isolate account events in customer views |

### Records that remain platform-global or shared

- `risk_control_state` and `system_safety_state`: global operational kill-switch/system-safety state. Customer accounts must not set or read these singleton controls. A customer-specific pause/risk configuration must be a distinct account setting.
- `operator_auth_attempts` and `operator_totp_state`: operator security controls only.
- `user_auth_attempts` and `user_totp_state`: authentication/security infrastructure, not tenant business data.
- `corporate_action_revisions`: shared, append-only market reference data.
- Static market-data caches and shared public research catalogues: shared service data; enforce quotas/caching, not account ownership.
- `research_hypothesis_families`: B2-A adds nullable `owner_user_id`, but `family_id` remains the global primary key. Private reads/writes are not enabled yet. B2-C must introduce an owner-scoped identity (a new surrogate key plus unique `owner_user_id, family_id`, or equivalent) before two owners can register the same canonical family.

## 4. Target account authorization model

1. Authenticate a customer from the C2 session and obtain `principal.user_id` exclusively from the persisted session.
2. Resolve a requested `trading_account_id` with a query equivalent to `WHERE id = :account_id AND owner_user_id = :principal_user_id AND status = 'active'`. Do not first fetch by ID and then trust an unvalidated body/header owner.
3. Return a generic 404 for nonexistent, inactive, or non-owned account IDs to avoid account enumeration.
4. Pass an immutable server-created account context into repositories/services. Do not accept owner ID or account owner from client request models.
5. Every account-owned query uses the context account key. Update/delete/approve/cancel uses a scoped predicate in the same DB transaction. A successful authorization at route entry is not sufficient if a later service reloads a row by bare ID.
6. Child records such as fills, broker events and reconciliation details must be related to the same account by composite database constraints, not only Python checks.
7. Customer responses must not serialize platform-level audit, broker credentials, raw provider payloads, other accounts, or hidden operational metadata.

B2-E now implements PostgreSQL Row-Level Security as defence-in-depth for 14 identity, account, trading and audit tables. It uses transaction-local `app.user_id` / `app.trading_account_id` context, FORCE ROW LEVEL SECURITY and a dedicated non-owner, non-superuser, non-BYPASSRLS, NOINHERIT customer runtime role. The restricted role receives only the columns and tables needed by the first customer read/research surface; it has no session, broker-credential, strategy, risk, execution, reconciliation, audit or operator-state grants. The CI suite proves context reset on pooled-connection reuse. RLS does not replace explicit application-level ownership checks.

## 5. Safe legacy-data migration

Existing rows belong to the legacy single-installation system; they must **not** be silently assigned to the first customer or to an arbitrary account.

B2-A (`3a120b2a2026`) adds nullable account foreign keys to the legacy trading tables and nullable user/account attribution to audit and hypothesis families. Existing rows remain NULL and remain reachable only through legacy/operator paths. The migration never assigns legacy data to the first customer or to an inferred account. It also retains the pre-existing global uniqueness of strategy names as a conservative compatibility boundary. New customer repositories must reject or ignore NULL-scoped rows. Backfill is allowed only from an explicit, audited mapping that proves which existing broker account belongs to which customer. A later migration can make columns NOT NULL only after the legacy dataset has been intentionally migrated or archived and all counts/references have been reconciled.

No destructive rewrite, automatic reassignment, live broker lookup, or Neon Production migration is part of this design increment.

## 6. Required B2 test matrix

- User A cannot list, read, mutate, approve, reject, cancel, or reconcile User B's account data by substituting an account UUID.
- User A cannot access User B's orders by order primary key, client order ID or broker order ID.
- User A cannot link a fill, broker event or reconciliation row to User B's order/account; composite FKs reject mismatched account parents.
- Every list endpoint is filtered by account, including snapshots, fills, audit, risk events, proposals and history.
- Every update/delete uses account-scoped SQL predicates; test object-IDOR and nested-IDOR cases.
- Account owner cannot be changed through update payloads; deactivated/suspended/deleted accounts fail closed.
- Strategy configuration rows with a non-null account key are not visible outside that account. The R119 global uniqueness of strategy names remains temporarily in force; a later migration must test and replace it before same-named per-account strategies are supported.
- Two users can register the same canonical research family without reading or overwriting each other's private metadata/results.
- Legacy NULL-account rows are not returned to any customer, but remain available to the controlled legacy/operator flow.
- B2-E RLS denial, non-owner/NOINHERIT/NOBYPASSRLS role attributes, column-level grants, owner-scoped research insert and pooled-connection context reset were validated on PostgreSQL 16 in run 46336854906.
- Existing operator safety and legacy application login tests remain green; C2 remains a distinct customer trust domain.
- No customer trading route is enabled until all above tests and route-specific service checks pass.

## 7. Implementation sequence

- **B2-A — Schema and legacy-row inventory:** add nullable account keys, supporting indexes and composite fill/order constraints; preserve legacy NULL rows and the existing strategy-name uniqueness. A PostgreSQL 16 CI run must prove both the migration and pre-existing row preservation before this increment is accepted.
- **B2-B — Scoped repositories:** account-context object, owned-account resolver, and scoped repository methods for orders, fills, snapshots, proposals, strategies, risks, reconciliation and audit.
- **B2-C — User-owned research:** scope research families by owner and prove two-user isolation.
- **B2-D — Customer API surface:** introduce separately prefixed customer/account routes only after B2-A/B/C tests pass; keep legacy endpoints operator-only.
- **B2-E — Defence-in-depth:** validated in isolation on PostgreSQL 16; 14 tables use FORCE RLS, a least-privilege customer runtime role is provisioned in CI, and two-user plus pooled-context-reset tests pass. Production role/connection composition and persistent rate-limit wiring remain release prerequisites.

## 8. Non-goals and release gates

No public signup, no customer access to legacy global routes, no live trading, no live orders, no Alpaca credentials, no broker credential decryption endpoint, no Neon Production, no production deployment, and no change to `main`.

Source evidence used for this review: the successful C2 PostgreSQL 16 run and its checksum-verified reconstructed source artifact, plus the 263-file static inventory. The inventory labels every route/model as requiring manual review; this document is the first manual policy layer, not a blanket claim that all code is tenant-safe.


## B2-D implementation status — 2026-11-30

- Isolated router `routers/customer_api_v1.py` and shared C2/customer API session helpers `customer_sessions.py` are installed in the reconstructed source package.
- B2-D workflow run `46334988298` succeeded on commit `a6779d87e51a2bfdf309a3af18873e192b131994`: 86 passed, 1 non-failing Starlette/httpx deprecation warning, 0 failed.
- Customer API router is deliberately not imported or mounted by production `app.py`; only 13 existing router mounts are reported in the inventory.
- C2 auth cookie remains scoped to `/api/customer-auth`; a separate same-session alias is scoped to `/api/customer`. Both are Secure, HttpOnly and SameSite=Strict, and both are cleared on logout/logout-all.
- The isolated route exposes only active Alpaca Paper account read views, scoped persisted orders/position/equity history, and private research family list/preregistration. No broker execution or process-global trading state is imported.
- B2-E remains a hard release gate: PostgreSQL RLS/least-privilege role validation, pool context reset/leak testing, real persistent API limiter wiring, and customer-route end-to-end IDOR validation are still required.
- No route was switched to customer authentication; legacy/operator trust domains remain unchanged.

## B2-D/B2-E implementation and validation — 2026-11-30

- B2-D isolated customer API: [run 46334988298](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46334988298), 86 passed. The router is implemented, but not imported or mounted by production `app.py`.
- B2-E PostgreSQL RLS and least privilege: [run 46336854906](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46336854906), **90 passed, 1 non-failing warning, 0 failed**.
- Validated commit: `9cb9bcb2525b012b884aa004a3393ebfc9fa155c`; migration head: `5e120b2e2026`.
- The 14-table RLS migration preserves pre-existing legacy NULL-scoped rows and does not infer a customer owner.
- `trader_customer_runtime` is a distinct, non-owner/non-superuser/non-BYPASSRLS/NOINHERIT role. Its customer-facing grants are column/table limited; it has no `user_sessions`, broker credential, global strategy/risk/execution or operator-control access.
- `customer_rls.py` uses transaction-local PostgreSQL context. The tests prove cross-user denial, hidden legacy NULL rows, owner-only private research, failed forged-owner insert, and context reset on pooled connection reuse.
- Inventory at B2-E: 276 source files, 67 route decorators, 13 router mounts, 23 SQLAlchemy model candidates, 315 external-sink candidates, 0 parse errors; artifact ID `15340251793`.
- **No customer route has been mounted or enabled.** Production wiring of the separate authentication/data factories, persistent API limiter, trusted-origin/reverse-proxy path and final end-to-end IDOR review are still required.
- `main` remains unchanged; no Neon Production, deployment, Alpaca key, broker call, paper execution or Live mode was involved.


## B2-F runtime composition — 2026-11-30

- B2-F: [run 46338952016](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46338952016), **91 passed, 1 non-failing warning, 0 failed**.
- Validated commit: `6f1c3bcc35b39af994ead46c80fce899b843c5d8`.
- FastAPI uses separate privileged authentication/session and restricted customer-data session factories. The customer router is included only through the explicit `TRADER_CUSTOMER_API_ENABLED` gate (default false) and requires a distinct `TRADER_CUSTOMER_DATABASE_URL` plus canonical HTTPS origin.
- Persistent customer IP+user throttling is injected from the control-plane repository; restricted runtime preflight checks actual DB role, membership/attributes, FORCE RLS, policy set and table/column grants.
- Synthetic PostgreSQL HTTP tests confirm owner isolation for accounts, orders, positions, equity and research, generic 404, CSRF, legacy-row hiding, and transaction-local context reset on pooled reuse.
- Inventory: 278 source files, 67 routes, 14 mount statements (one conditional), 23 model candidates, 315 external sinks and 0 parse errors; artifact ID `15341073647`.
- **No customer route has been enabled in a hosted environment.** Real restricted-role secret lifecycle, reverse-proxy and cookie/origin behavior, deployment smoke tests, monitoring/rollback and independent final IDOR review are still required. `main` remains unchanged; no Neon Production, deployment, Alpaca keys, broker calls or Live mode.
