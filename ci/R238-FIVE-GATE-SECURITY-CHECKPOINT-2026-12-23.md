# R238 — five-gate security continuation (23 December 2026)

## Change committed

Commit: 619a94480d73990f2775d888acbcce664fa561a3

The PostgreSQL 16/18/19 workflow now checks effective grants on `broker_event_quarantine` after the R238 migration:
- `trader_customer_runtime`: must have no SELECT, INSERT, UPDATE, or DELETE table privilege.
- `trader_customer_paper_control_worker`: must have SELECT and INSERT only; UPDATE and DELETE must be false.
- The control worker must have sequence USAGE to allocate quarantine IDs.

This matches the migration's explicit comment that customer runtime receives no grants and prevents the presence of the customer SELECT policy from being mistaken for effective access.

## Source review finding

The migration creates `r238_customer_quarantine_read` for `trader_customer_runtime`, but grants no table privilege to that role. The new CI assertion now verifies that the role has no effective table grants. The policy is therefore dormant unless a separate grant exists; this is intentional fail-closed behavior, but the unused policy should be removed in a future migration or explicitly documented. No customer-facing quarantine read path is claimed.

The control worker receives SELECT/INSERT on the quarantine table, not UPDATE/DELETE. The worker's row policies require an active matching account sync lease. The CI privilege check verifies table grants, not yet the runtime behavior of those policies.

## Five gates

1. **Migration:** R238 workflow runs Alembic upgrade on disposable PostgreSQL 16/18/19; no hosted run for this commit exists yet.
2. **RLS/two-account:** catalog checks plus effective grants are now asserted; real two-account visibility/denial test is still missing.
3. **Concurrency:** existing R211 50-writer test covers its own CAS/concurrent-creation scope; it is not proof of 50 concurrent R238 broker-event deliveries. R238-specific stress test remains missing.
4. **Worker/fencing:** effective SELECT/INSERT-only quarantine privileges are now asserted; stale-lease and cross-account runtime policy tests remain missing.
5. **CI:** workflow configuration is committed; GitHub Actions returned zero push runs for this commit. No CI pass is claimed.

## Safety

No remote database was contacted, no migration was applied to Neon, no deployment or KMS activation occurred, and no broker order was submitted. PR #4 remains draft and unmerged.
