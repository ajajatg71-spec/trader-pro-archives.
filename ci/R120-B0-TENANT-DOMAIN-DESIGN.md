# R120-B0 — tenant and broker-account domain design

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Input: R120-A source review
Status: **DESIGN ONLY — NO MIGRATION OR RUNTIME CODE**

## 1. Decision

The initial SaaS identity boundary is a verified user who owns one or more trading accounts. Every trading-data operation is scoped to a trading account that the authenticated user is authorized to access. The server resolves this relationship; the browser never chooses an owner ID or gains access by submitting an account ID.

The existing installation-wide account is treated as a legacy account during migration. It is not automatically shared with new users.

## 2. Logical entities

### User
- `id`: UUID primary key.
- `email_normalized`: unique, normalized login identifier.
- `password_hash`: Argon2id encoded hash; never plaintext.
- `status`: pending_verification / active / suspended / deletion_pending / deleted.
- `email_verified_at`, `created_at`, `updated_at`.
- `credential_version`: monotonically incremented after password/security changes.
- No role field grants operator access. Operator identity remains a separate trust domain.

### Trading account
- `id`: UUID primary key.
- `owner_user_id`: FK to users, NOT NULL.
- `broker`: initially alpaca only; enum/constraint rather than free-form.
- `environment`: paper only in the first SaaS release.
- `provider_account_id`: verified broker account identifier, unique within provider/environment.
- `display_name`, `status`, `created_at`, `updated_at`.
- Optional `is_default` with a partial unique constraint for one active default per owner.
- Ownership must be checked server-side on every route, repository, job and broker operation.

### Broker credentials
- One credential envelope per trading account and broker environment.
- Store ciphertext, nonce, authentication tag, key version and rotation metadata only.
- Encrypt with envelope encryption backed by a managed KMS/secret store. The wrapping key never lives in Postgres, Git, the image or frontend.
- The broker adapter is constructed from a resolved account context; remove reliance on a single module-global customer credential.
- No Alpaca keys are needed to build or test the schema. CI uses fake encrypted fixtures and a stub broker.

### Future session entity (R120-C)
- Opaque random session token shown only in a Secure, HttpOnly cookie.
- Persist only a cryptographic hash of the token.
- Bind session to `user_id` and `credential_version`.
- Include created, last_seen, absolute expiry and revoked timestamps.
- Rotation, logout and logout-all are transactional and immediately visible to all workers.
- No session implementation is part of this B0 design-only increment.

## 3. Ownership classification of existing data

| Existing table/state | Target scope | Required change |
|---|---|---|
| `strategy_configs` | trading account | Add `trading_account_id`; change global unique name to account-scoped uniqueness |
| `orders` | trading account | Add `trading_account_id`; scope client/broker order IDs and every repository predicate |
| `fills` | inherited through order and explicit account scope | Add/derive account scope; enforce order/account consistency |
| `account_snapshots` | trading account | Add account FK |
| `position_snapshots` | trading account | Add account FK |
| `strategy_proposals` | trading account | Add account FK; scope proposal IDs |
| `broker_event_inbox` | trading account | Add account FK; scope provider event IDs and idempotency |
| `reconciliation_runs` | trading account | Add account FK; scope run IDs |
| `risk_control_state` | trading account | Replace singleton with per-account state |
| `system_safety_state` | platform + trading account | Separate platform emergency stop from per-account execution state |
| `audit_events` | user/account or platform/operator | Add nullable user/account context and event classification; keep operator audit separately searchable |
| `risk_events` | trading account | Add account FK and scoped queries |
| `research_hypothesis_families` | user (or account if tied to positions) | Add owner scope; default private |
| `corporate_action_revisions` | platform-global reference data | Keep shared, read-only and independent of customer data |
| `user_auth_attempts` | platform abuse-control | Retain global/IP throttling; add keyed login-identifier dimension and bounded retention |
| `user_totp_state` | per-user MFA factor | Replace singleton with per-user factor/replay counter; do not share counters between users |
| `operator_auth_attempts` | operator trust domain | Keep separate from customer identity and login controls |
| `operator_totp_state` | operator trust domain | Keep separate; singleton is acceptable only if there is exactly one provisioned operator identity |

The JSON state file and JSONL history are not database tables, but are critical customer-data stores. The current `state.json` contains targets, limits, strategy settings, pending proposals, pause state, tracked Congress/13F data and other mutable application state. `history.jsonl` contains account activity and messages. Both must become account-scoped before multi-user access is enabled. The existing backup routine must be redesigned so a restore cannot mix tenants.

## 4. Constraint and idempotency changes

Current globally unique keys must be reviewed before tenant columns are added:

- `strategy_configs.name` → unique `(trading_account_id, name)`.
- `orders.client_order_id` and `orders.broker_order_id` → uniqueness scoped to broker account/provider.
- `fills.broker_fill_id` → scoped to broker account/provider.
- `broker_event_inbox.event_id` → scoped to broker account/provider.
- `reconciliation_runs.run_id` → scoped to trading account.
- `strategy_proposals.proposal_id` → scoped to trading account.
- `corporate_action_revisions(source, event_id, revision)` remains globally unique.

For each mutation, use an account-scoped SQL predicate in the same statement. Do not fetch a row by object ID and check ownership afterward. Foreign-account identifiers must behave as not-found.

## 5. Execution boundary

The current global broker client and singleton risk/safety state are the largest non-database obstacles to SaaS.

Before any account is enabled:
1. Resolve the authenticated user from a validated session.
2. Resolve the requested account using `trading_accounts.id AND owner_user_id`.
3. Decrypt the credential envelope only inside the broker adapter boundary.
4. Verify provider account identity and Paper environment on each connection lifecycle.
5. Pass an immutable account context into risk, order, reconciliation, event and audit services.
6. Scope every database query and idempotency key to that account.
7. Keep a platform-wide emergency stop independent from account-level pause/safety states.
8. Never select an account based only on an untrusted request body or a global environment variable.

A user with two broker accounts must not see, reconcile, pause, or submit orders for the other account unless explicit membership/authorization is introduced later. The first release does not include shared organizations or delegated trading access.

## 6. Legacy data migration strategy

No production database was accessed for this design. A future migration must run first against a disposable PostgreSQL database populated from synthetic legacy fixtures.

1. Create a dedicated legacy owner and legacy trading-account row for the existing installation's data.
2. Backfill all existing account-owned rows to that legacy account in a transaction.
3. Validate row counts, foreign-key consistency, scoped uniqueness and checksums before adding NOT NULL constraints.
4. Do not assign historical records to every new user.
5. Preserve global market reference data separately.
6. Keep the legacy account inaccessible to new users until an explicit owner transfer process is approved.
7. Take and verify an encrypted backup before any real migration; production migration requires a separate explicit approval.

## 7. R120-B0 acceptance tests to add before schema migration

Use PostgreSQL 16 in CI and deterministic synthetic identities:
- User A cannot resolve User B's trading-account ID.
- User A cannot list, read, mutate or delete User B's orders, fills, snapshots, proposals, events, reconciliation runs, risk state or research registry.
- Cross-account object IDs return the same not-found response as unknown IDs.
- Tenant-scoped uniqueness permits the same client order ID in different accounts but rejects duplicates within one account.
- Fill/order and broker-event/account consistency is enforced by database constraints.
- Account selection cannot be overridden by request body, query parameter or header.
- Two account contexts can use stub brokers with different synthetic account identities without shared state.
- Platform-wide reference data remains read-only and shared.
- Operator controls cannot be invoked through customer credentials.

## 8. Required implementation order

1. B0 schema/domain design review and approval.
2. B1 identity/account schema migration against disposable PostgreSQL.
3. B2 repository/service account context and tenant isolation tests, one resource family at a time.
4. C1 database-backed sessions and cross-worker revocation.
5. D account verification, recovery, MFA lifecycle and deletion/export.
6. E observability, secrets, backups and operational controls.
7. F security/privacy review and release approval.

No production data, Neon Production, Alpaca credentials, broker orders, or Live trading are part of this work package.
