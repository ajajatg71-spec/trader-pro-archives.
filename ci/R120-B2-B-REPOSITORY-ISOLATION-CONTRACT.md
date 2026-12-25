# R120-B2-B — Account-scoped repository boundary

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Parent validation: R120-B2-A PostgreSQL 16 workflow run 46331578985, commit e874f995c485e26b102c1b2bd2d197ec5a66263f
Status: implementation contract and test gate; no customer route enabled

## Security invariant

A customer principal is derived only from the persisted C2 session. A requested account identifier is never authority by itself. A repository operation receives a server-resolved immutable account context and applies the account predicate in the same SQL statement/transaction as the read or mutation.

No repository method may accept a bare customer-supplied owner_user_id. No customer-facing method may fall back to a NULL account key, a process-global broker, process-global strategy state, or an unscoped legacy query.

## Immutable context contract

Introduce a frozen, slotted value object:

- `user_id: UUID`
- `trading_account_id: UUID`

The only resolver is a service that queries `trading_accounts` with all of:
`id = requested_account_id AND owner_user_id = authenticated_principal.user_id AND status = 'active'`.
Missing, inactive, and foreign-owned accounts all produce the same not-found result. The resolver must not commit, mutate ownership, or trust user/account identifiers from request bodies beyond the requested account selector.

## Repository contract

Every customer repository entry point takes the resolved context as a required positional/keyword argument; there is no optional context parameter.

| Resource | Required read/write predicate | Forbidden pattern |
|---|---|---|
| orders | `orders.trading_account_id = context.trading_account_id` | `get(OrderRecord, order_id)` or lookup by broker/client ID alone |
| fills | account predicate on fills and same-account parent order | load fill/order by ID, then check in Python |
| account snapshots | account predicate plus bounded time window | latest global snapshot |
| position snapshots | account predicate plus symbol/time filters | global current positions |
| strategy configs | account predicate; retain global unique-name restriction until reviewed migration | process-global `ST` or name-only lookup |
| strategy proposals | account predicate for every lifecycle state transition | proposal_id-only mutation |
| risk events | account predicate for customer risk views | exposing platform-wide risk events |
| broker event inbox | account predicate and account-scoped event idempotency | global broker event lookup |
| reconciliation runs | account predicate; customer reconciliation only after per-account broker adapter exists | triggering global reconciler |
| audit events | `actor_user_id = context.user_id AND trading_account_id = context.trading_account_id` | exposing operator/platform audit stream |

For every update/delete/approval/cancel operation, combine the account predicate and resource identifier in the SQL UPDATE/DELETE predicate and require exactly one affected row. Return the same not-found response for absent and foreign-owned resources.

Child relationships must retain database enforcement. In particular, fills must not be attached to an order belonging to a different account. Do not relax B2-A's composite foreign key or nullable legacy compatibility.

## Transaction and session rules

1. Resolve the account and perform the resource operation in one request-scoped database session and transaction.
2. Do not carry account context in process-global variables, thread locals, cached mutable state, or broker singleton state.
3. Do not commit inside repository helpers; transaction ownership remains with the application service.
4. Any broker call must be downstream of explicit Paper-only account configuration and an account-specific broker adapter. Until that exists, B2-B repositories are database-only and cannot submit, cancel, or reconcile broker orders.
5. Legacy rows with `trading_account_id IS NULL` remain invisible to customer repositories. No automatic backfill or ownership inference.
6. Customer routes remain disabled for account/order/portfolio resources until B2-D and B2-E release gates pass.

## Mandatory isolation tests

Use two synthetic users A/B and one active Paper account each. Create data for both accounts and legacy NULL rows. For each resource listed above, assert:

- A's list/get returns only A's records; B's records and NULL legacy records are absent.
- A cannot get, update, delete, approve, reject, or cancel B's resource by guessing its ID.
- A cannot attach a fill, broker event, or reconciliation child to B's parent.
- A cannot use a valid account ID belonging to B; account resolver returns generic not-found.
- Inactive accounts are denied identically to foreign accounts.
- Every mutation is scoped in SQL, verified by affected-row count; race tests change resource ownership/state between preflight and mutation where schema permits.
- No repository method can be called without a context (signature/contract test).
- Two independent SQLAlchemy sessions/workers do not share tenant context.
- Legacy NULL rows remain untouched and invisible.
- Customer audit results exclude operator events and events for B.

Run the suite against isolated PostgreSQL 16 with the full Alembic chain, plus SQLite only as a secondary compatibility check. CI must report test counts and database dialect. A passing schema test alone is not B2-B approval.

## Sequence and stop conditions

B2-B must be delivered as a dedicated repository/service patch and tests, then validated on isolated PostgreSQL 16. It must not change route dependencies or expose customer data. If a legacy service cannot be safely scoped without changing its process-global broker/configuration semantics, leave it legacy/operator-only and document the blocker rather than adding a superficial account filter.

No changes to `main`, Neon Production, deployment, signup, customer portfolio/order routes, Alpaca credentials, broker calls, or Live mode are authorized by this stage.


## Implementation and validation result — 2026-11-30

**Status: B2-B repository foundation implemented and validated on isolated PostgreSQL 16. Customer routes remain disabled.**

- Validation workflow: [run 46332804980](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46332804980)
- Validated commit: `5de7377cf54dbbd64ddd2b4fae5b549dc7c4e496`
- Full targeted R120 suite: **58 passed, 1 warning, 0 failed** (Python 3.12; PostgreSQL 16).
- Alembic chain through `3a120b2a2026` passed, including pre-migration legacy rows remaining NULL-scoped.
- B2-B source bundle checksum and XZ integrity passed; modules compiled; tenant repository was included in the generated source inventory.
- Final inventory: 267 source files, 60 production route decorators, 23 SQLAlchemy model candidates, 0 parse errors.
- CI evidence artifact: `trader-pro-r120-source-inventory` (artifact ID `15338950863`); it contains the inventory JSON and reconstructed source review archive.

### Delivered repository layer

The isolated source bundle adds `tenant_repositories.py` and `tests/test_r120_b2_scoped_repositories.py`. The implementation includes a frozen `AccountContext`, an owned-active-account resolver using the persisted principal user ID, SQL-level account filtering for the scoped repository families, account-scoped order lookups/status updates, same-account fill creation checks, and audit filtering by both account and actor. The repository layer is deliberately not mounted into FastAPI customer routes and does not call a broker.

### Scope boundary still in force

This result validates the repository foundation and its synthetic isolation suite; it is **not** approval to expose any legacy trading API to customer sessions. No customer account, portfolio, order, strategy, risk, history or reconciliation route is enabled. No backfill of NULL legacy data occurred. Research-family ownership still requires B2-C because `family_id` remains globally keyed. PostgreSQL RLS and least-privilege runtime-role testing remain B2-E. Paper broker integration and any Live capability remain out of scope.

One Starlette/httpx test-client deprecation warning remains in the existing test dependency stack; it did not fail the run and is not a tenant-isolation assertion.
