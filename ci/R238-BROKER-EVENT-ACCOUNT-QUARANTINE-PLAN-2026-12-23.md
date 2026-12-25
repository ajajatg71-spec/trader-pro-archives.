# R238 — account-bound broker events and business quarantine

Date: 23 December 2026
Base: `integration/nautilus-engine-boundary` at `66c89f84c27876bfa363a5e53cbaf9de4f480c35`
Working branch: `feat/broker-event-account-quarantine`
Status: six-track source audit complete; implementation contract recorded; no runtime changes, migrations, deployment, broker calls, or hosted CI dispatch.

## Executive decision

Do not extend the legacy global `BrokerEventProcessor.process_pending()` by merely adding an optional account UUID. Its current behavior claims a batch and calls `self.reconciliation.run()` once for the whole batch. That reconciliation reads the globally configured broker and writes through the legacy order repository. It is not a tenant-safe per-account reconciliation boundary.

The reconstructed SaaS source already has a stronger customer path:
- `customer_paper_sync.py` reads credentials for one explicit `trading_account_id`, verifies the Alpaca provider account ID before and after the read, and commits account/position/order/fill projections in one account-scoped transaction.
- `customer_paper_sync_queue.py` supplies per-account durable jobs and lease fencing.
- `customer_paper_worker_scope.py` binds the dedicated PostgreSQL control-worker role and transaction-local account context.
- `OrderRecord` has `trading_account_id`, `broker_order_id`, and `client_order_id`; the tenant sync resolves fills by both account and broker order ID.

R238 should integrate broker notifications into this customer Paper queue and projection path. It must not route customer events through the legacy global reconciliation service.

## Six parallel workstreams

### 1. Account binding

The current `BrokerEventRecord.trading_account_id` is nullable for historical compatibility. `BrokerEventProcessor.receive()` does not accept or persist it. The standalone listener currently has one environment credential pair and does not resolve a verified SaaS account before accepting events.

Required contract:
- Resolve the remote Alpaca Paper account identity from the same credential context that authenticated the stream.
- Match exactly one active `TradingAccountRecord` where broker is Alpaca, environment is Paper, and `provider_account_id` equals the verified remote account ID.
- Pass the resolved UUID explicitly to the event intake.
- Reject/quarantine missing, inactive, ambiguous, or mismatched identities; never infer a tenant from an order identifier.
- Preserve historical NULL-account inbox rows; do not backfill them.

### 2. Order binding

The current inbox stores broker/client order IDs as plain indexed strings and does not store a local order FK.

Required contract:
- Resolve by `trading_account_id` plus broker order ID and/or client order ID.
- If both IDs are present, both must resolve to the same `OrderRecord`.
- Verify immutable identity fields (symbol and side) against the order.
- A missing parent, cross-account match, conflicting identifiers, or immutable-field mismatch must not be processed as a normal event.
- Add a nullable `order_id` only with a composite FK `(trading_account_id, order_id) -> orders(trading_account_id, id)`, so a valid account cannot reference another tenant's order.
- Keep the order FK nullable only for legacy/unresolved records; new accepted events require a verified account and order association or an explicit quarantine reason.

### 3. Distinct business quarantine

The existing `dead_letter` state is a retry-exhaustion state in the technical inbox. It is not a business quarantine.

Required contract:
- Add a separate durable quarantine record with immutable event reference, reason code, first/last observation timestamps, resolution state, and safe metadata only.
- Reason codes are bounded and non-sensitive: `account_unbound`, `order_unresolved`, `order_conflict`, `late_event`, `payload_conflict`, `unsupported_event`.
- Do not copy raw headers, credentials, complete provider envelopes, or unbounded exception text.
- Preserve the original inbox row and payload hash; quarantine must never silently discard or rewrite the event.
- Unknown-account events remain in a restricted intake state and must not be assigned to any customer tenant.

### 4. Transaction atomicity

Required contract:
- Inbox insert, verified account/order binding, and quarantine insert/update must occur in one PostgreSQL transaction.
- Identical event replay is idempotent.
- Reuse of the same provider event ID with a different canonical payload hash is a conflict and must be quarantined, not treated as a harmless duplicate.
- The composite account/order FK is the final database guard.
- Any write failure rolls back the inbox/quarantine/audit changes together.
- Add a migration that preserves old NULL account rows and does not make an unsafe NOT NULL conversion.

### 5. Per-account reconciliation

Required contract:
- A broker notification is a trigger to enqueue the existing `CustomerPaperSyncJobRecord` for exactly the verified account.
- Do not call `ReconciliationService.run()` from the customer-event path; it is a legacy global reconciliation routine.
- The existing customer sync worker reads credentials scoped to one account, verifies the provider account identity, and persists orders/fills/snapshots in one transaction.
- After the customer sync has projected the account's orders, unresolved events are re-bound by account and order ID. Only then can a per-account event be acknowledged.
- A late or contradictory event remains quarantined until the corresponding account-scoped sync supplies enough evidence. It must not mutate terminal order state or trigger a broker mutation.
- Event completion must be fenced by the customer sync lease token/account identity; stale workers cannot resolve or acknowledge another worker's event.
- RLS, grants, worker role access, and transaction-local account context must explicitly include any new quarantine table. Do not rely on the legacy operator policy for the customer worker.

### 6. Tests and proof

Existing focused baseline executed locally against the R647 reconstructed source:
```
python -m pytest -q \
  tests/test_broker_events.py \
  tests/test_alpaca_trade_updates.py \
  tests/test_order_lifecycle.py \
  tests/test_alpaca_paper_reconciliation_e2e.py

29 passed in 5.63s
```

These tests validate current behavior only; they do not validate R238.

Required new tests:
- Account identity missing, inactive, ambiguous, and provider-ID mismatch.
- Broker order ID and client order ID both match; one-sided match; mismatch; no match; cross-account match.
- Same event ID/same payload replay; same ID/different payload conflict.
- Quarantine insertion and inbox persistence atomic rollback.
- Late event after terminal order; no terminal-state regression.
- Quarantine resolution after account-scoped sync; unresolved event stays quarantined.
- RLS positive and negative access for two distinct customer accounts and the dedicated worker role.
- Fencing: stale lease cannot resolve or acknowledge an event.
- PostgreSQL 16, 18, and 19 matrix.
- 50 concurrent event submissions / duplicate deliveries with no duplicate binding or cross-account visibility.

## Migration and release constraints

The migration graph contains multiple historical branches that have been merged. Running `python -m alembic heads` against the R647 reconstructed source reports exactly one current head: `e227wip2026`. The R238 migration should therefore descend from that verified head, then rerun `alembic heads` and the full upgrade chain to prove that no second head was introduced. The older broker-event and customer Paper migrations remain distinct historical paths within the merged graph.

The current RLS migrations explicitly enumerate tenant tables and account tables. A new quarantine table must be added to both relevant RLS/policy and grant/role inventories, plus the customer worker's minimal privileges. This must be validated on the full schema, not just with SQLite metadata creation.

## Current evidence and stop conditions

- R647 GitHub Actions run on the base commit: success; PostgreSQL 16/18/19 lanes and the existing R219/R221/R227/R210/R211 checks succeeded.
- Local focused baseline: 29 passed.
- No R238 code has been applied or claimed as tested.
- No CI dispatch, hosted runner spend, remote migration, Neon access, KMS activation, deployment, Paper order, or Live order was performed.
- The branch is isolated and must remain unmerged until the R238 implementation and all PostgreSQL proofs pass.

## Implementation order within the six parallel tracks

Work can proceed concurrently on schema design, account/order resolver, quarantine state model, worker queue integration, and tests, but merge/release is gated on all six contracts agreeing. The first code change should be one cohesive patch over the reconstructed source, replayed through the canonical R120 reconstruction workflow. Do not patch the server's preserved `original` or `reconstructed-r238` directories directly.
