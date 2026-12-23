# R238 — local implementation checkpoint (23 December 2026)

## Result

A first executable R238 implementation prototype was built and tested locally against the exact R647 PostgreSQL-18 reconstructed source artifact (base commit `66c89f84c27876bfa363a5e53cbaf9de4f480c35`). It is **not yet committed as application source** on this branch. PR #4 therefore remains a design/validation draft, not an integrated code release.

## Prototype files changed locally

- `db/models.py`: inbox gains nullable `order_id`, `payload_sha256`, and `sync_job_id`; inbox status gains `awaiting_sync` and `quarantined`; new distinct `BrokerEventQuarantineRecord` with bounded reason codes and composite account/order FK.
- `customer_broker_event_intake.py`: account identity resolution from the authenticated stream context; order resolution scoped by account and both provider/client identifiers; symbol/side consistency checks; canonical payload hashing; idempotent replay; same-account payload conflict quarantine; unknown account quarantine without tenant assignment; transactional enqueue of the existing per-account Paper sync job; late terminal-order event quarantine; lease-fenced post-sync resolution.
- `customer_paper_sync_worker.py`, `customer_paper_worker_runtime.py`, `customer_paper_worker_supervisor.py`, `scripts/run_customer_paper_sync_worker.py`: optional event-resolution callback wired to the existing separate control-plane session factory; callback executes after successful read-only sync and before queue completion.
- `alembic/versions/f238b3e4c901_account_bound_broker_event_quarantine.py`: additive migration descending from the verified single Alembic head `e227wip2026`; legacy nullable account rows are preserved; composite FK, distinct quarantine table, RLS, and lease-scoped control-worker policies/grants.
- `tests/test_customer_broker_event_intake.py`: focused intake, conflict, quarantine, rollback, and fenced resolution tests.

## Local validation

Command:
```bash
python -m pytest -q \
  tests/test_customer_broker_event_intake.py \
  tests/test_broker_events.py \
  tests/test_broker_event_worker.py \
  tests/test_alpaca_trade_updates.py \
  tests/test_order_lifecycle.py \
  tests/test_alpaca_paper_reconciliation_e2e.py \
  tests/test_customer_paper_sync_worker.py \
  tests/test_customer_paper_worker_runtime.py \
  tests/test_customer_paper_worker_entrypoint.py \
  tests/test_customer_paper_sync_queue.py
```

Result: **73 passed, 4 subtests passed**.

Additional checks:
- `py_compile` passed for all modified Python files.
- `alembic heads` reports exactly one head: `f238b3e4c901`.
- R238 migration itself compiled to PostgreSQL DDL using an isolated Alembic PostgreSQL offline Operations context: passed (22 SQL statements).
- A full-chain `alembic upgrade head --sql` did not complete because an earlier existing migration (`4c120c2c2026`) performs a data query and is not offline-SQL compatible. This is a pre-existing full-chain limitation, not evidence that R238 migration has run on PostgreSQL.

## Six-track status

1. Account binding: implemented in local prototype; provider account ID is a required trusted argument from the authenticated stream context.
2. Order binding: implemented in local prototype; both identifiers must resolve to the same account-scoped order; composite FK prevents cross-account reference.
3. Business quarantine: implemented in local prototype, distinct from technical dead-letter; bounded reason codes; no raw provider envelope or credentials.
4. Atomicity: inbox, quarantine, and sync-job enqueue use the caller's single transaction; explicit rollback test passes.
5. Per-account reconciliation: event notifications enqueue the existing account-scoped read-only Paper sync; events are acknowledged only by the existing dedicated control worker after a successful sync and a live matching lease. The legacy global reconciliation path is not called.
6. Tests: 73 focused/regression tests pass locally. PostgreSQL 16/18/19, RLS role grants/policies, two-account isolation, and 50-way concurrency still require CI validation.

## Remaining blockers / release gates

- The local prototype files have not yet been committed into the GitHub branch. PR #4 currently contains only the plan and this checkpoint report.
- No real PostgreSQL server was used for the R238 migration or RLS runtime tests.
- No 50-concurrent-transaction stress test has been run.
- The provider stream adapter has not yet been wired to call `receive_customer_broker_event` with the authenticated provider identity; do not activate the new path until this is reviewed.
- No GitHub Actions run was dispatched. The R120 workflow matrix can consume hosted runner minutes.
- No remote migration, Neon access, KMS activation, deployment, container operation, or broker order was performed.

## Decision

The local prototype demonstrates the core account/order/quarantine/queue/lease design and passes its focused SQLite regression suite. It is not yet a mergeable or production-ready feature. Next: commit the reviewed source patch to this isolated branch, wire the authenticated stream adapter, then validate PostgreSQL 16/18/19 and the two-account/50-concurrency/RLS cases before any activation.


## Race-condition hardening addendum

A further race was identified and closed in the local prototype: an event can arrive after the worker's event-resolution query but before the sync job's lease completion. Merely attaching that event to the in-progress job could leave it waiting forever.

The prototype now adds `customer_paper_sync_jobs.sync_requested`. Intake sets it while an account job is in progress. The worker's fenced completion uses one conditional SQL update: if the flag is set, the job returns to `pending` and clears the previous success snapshot fields; otherwise it becomes `succeeded`. The update is serialized against intake's row lock. Column-level grants were added for the queue worker and trusted dispatcher. A deterministic regression test simulates an event arriving exactly after the resolver pass and proves a second sync resolves it.

Updated local result: **74 passed, 4 subtests passed**. PostgreSQL R238 migration DDL compilation: passed (25 statements). This remains local-only and does not replace PostgreSQL 16/18/19 runtime/RLS/concurrency validation.


## R238 stream adapter integration update

A follow-on patch now wires the Alpaca Paper WebSocket listener to the tenant-bound intake path:
- Resolve the authenticated Alpaca account ID through the fixed Paper `GET /v2/account` endpoint before opening the database session.
- Reject HTTP redirects; no credentials are forwarded to a redirected host.
- The provider account ID is passed out-of-band to `receive_customer_broker_event`; it is never taken from the event payload.
- The listener defaults to `BROKER_EVENT_MODE=tenant` and refuses the legacy global reconciliation mode.
- Notifications persist through the existing account-scoped Paper sync queue; the stream remains read-only.

The adapter and stream changes are in `ci/patches/r238-stream-integration.patch` and are tested with mocked provider identity responses (success and redirect rejection).

## Updated clean-reconstruction validation

Both patches were applied in order to a fresh extraction of the R120 complete-source archive. The focused suite was then executed from that clean reconstructed tree:

```
78 passed, 4 subtests passed in 26.75s
```

This includes the new tenant stream adapter and fixed-endpoint/no-redirect tests. The core R238 patch and stream adapter patch both apply cleanly to the reconstructed baseline.

A full-suite run was also attempted on the clean tree, but the execution window expired after approximately 19% of tests; it is not counted as a pass and no final full-suite result is claimed.

## GitHub branch and CI status

- Core implementation patch is stored as `ci/patches/r238-implementation.patch.gz.b64`.
- Stream adapter patch is stored as `ci/patches/r238-stream-integration.patch`.
- The R120 workflow on the feature branch has an R238 application/validation step and includes the isolated feature branch in its push filter.
- PR #4 remains draft and unmerged.
- No GitHub Actions run for the feature branch has been observed; the workflow change is only on the feature branch, not the repository default branch. The available GitHub connector does not expose a workflow-dispatch action.
- No real PostgreSQL server was available in the local environment. PostgreSQL 16/18/19 migration, RLS runtime, two-account isolation, and 50-way concurrency remain unverified and are release blockers.
- No deployment, remote migration, Neon access, KMS activation, Paper order, or Live order was performed.

## Current decision

The source patch and tenant-stream integration are prepared and reproducible from the archived baseline; focused local validation passes. Do not merge or activate R238 until a maintainer-run or default-branch-enabled CI job proves the migration and RLS behavior on PostgreSQL 16/18/19, plus two-account isolation and 50-way concurrency.


## Five-gate continuation — 23 December 2026, 12:21 CET

1. **Migration / Alembic gate:** the two R238 patches were applied in order to a fresh extraction of `r120-complete-source.tar.gz`; all modified Python modules compile. A live PostgreSQL migration has not yet been executed in this local environment.
2. **RLS / two-account gate:** the workflow contains catalog assertions for FORCE RLS, named policies, and worker/customer roles. These assertions are not yet runtime proof of two-account non-disclosure; a dedicated two-account role test remains required.
3. **Concurrency gate:** no 50-transaction PostgreSQL stress result exists yet. Do not mark this gate passed.
4. **Worker / least-privilege gate:** the tenant listener adapter and account-scoped queue path are included in the patch; runtime database role privilege and lease-fencing tests on PostgreSQL remain pending.
5. **CI gate:** the branch workflow step is configured for PostgreSQL 16/18/19, but GitHub Actions has not produced a run for this feature branch. The connected GitHub integration exposes no workflow-dispatch operation; do not claim a hosted run.

### Fresh local validation in this continuation

From a newly extracted clean source archive, both patches applied without conflicts; `py_compile` passed; focused regression suite: **78 passed, 4 subtests passed in 14.20s**.

### Workflow syntax correction

Fixed a malformed nested f-string in the R238 PostgreSQL role assertion. The corrected assertion now computes `missing_roles` separately and asserts it is empty. This fixes a workflow-script syntax issue but is not a CI execution result.

### Exact status

R238 patch is reproducible and focused local tests pass. Gates 1–5 are not all closed: live PG migration, two-account RLS, 50-way concurrency, actual least-privilege DB runtime checks, and hosted CI evidence remain outstanding. PR #4 remains draft and unmerged.


## Independent clean-reconstruction replay — continuation

Replayed from the attached canonical source archive `trader-pro-r120-complete-source-pg18.zip` in a new working directory on 23 December 2026:
- Extracted `r120-complete-source.tar.gz` into a fresh source tree.
- Applied `R238-implementation.patch` and `R238-stream-integration.patch` from the review bundle in sequence; both dry-runs and applications completed without conflicts.
- `py_compile` passed for all R238-modified Python modules and the Alembic migration.
- Focused regression suite: **78 passed, 4 subtests passed in 5.49s**.

This confirms reproducibility and focused Python behavior against the clean archive. It does **not** close the PostgreSQL 16/18/19 live migration, two-account RLS, lease-expiry runtime, or R238 50-delivery concurrency gates. No hosted CI result is inferred from this local run.


## Repeatable continuation replay — 14:27 CET

A second independent replay was performed from the mounted `trader-pro-r120-complete-source-pg18.zip` archive in a newly created extraction directory:
- Both R238 patch files passed `patch --dry-run` and applied in sequence without conflicts.
- `py_compile` passed for all R238-modified Python modules and the Alembic migration.
- Focused regression suite rerun: **78 passed, 4 subtests passed in 6.06s**.

This repeat confirms the patch bundle remains reproducible. It is not a new feature-completion percentage and does not substitute for hosted PostgreSQL 16/18/19, RLS runtime, two-account isolation, stale-lease, or R238-specific concurrent-delivery evidence.


## Customer PWA account-switch race guard — 23 December 2026

A real customer-dashboard consistency issue was found: when a user switches between Paper accounts while the previous account's HTTP requests are still pending, a slower response could overwrite the dashboard's shared positions/orders/equity state after the selection changed.

Delivered:
- Added a monotonically increasing request generation with React `useRef`.
- Only the latest account-data request may publish results to the dashboard.
- Effect cleanup invalidates in-flight requests on account selection changes.
- Logout invalidates pending account requests before clearing customer state.
- Added the patch to the R120 reconstruction workflow after the R238 core and stream patches; workflow checks the guard is present.

Commit references:
- UI patch: `2d707b90ae0424a1a19e3ec18e0f37aac04f2612`
- Workflow integration: `d90c7425c764fe946e048c59df39c777a969bad9`

Clean reconstruction validation:
- Extracted the canonical `r120-complete-source.tar.gz` into a fresh directory.
- Applied R238 core patch, tenant stream patch, and customer PWA guard patch in order; dry-runs and applications all passed.
- `py_compile` passed for all R238-modified Python modules and migration.
- Focused backend regression suite: **78 passed, 4 subtests passed in 5.88s**.

The Python suite does not compile the React/TypeScript frontend. The frontend build/typecheck remains unverified because frontend dependencies are not installed in this runtime. No PostgreSQL server or hosted GitHub Actions run was available; no PostgreSQL/RLS/CI claim is made.


## Quarantine policy consistency correction — 23 December 2026

A review found that the migration created `r238_customer_quarantine_read` for `trader_customer_runtime`, while the intended least-privilege model and PostgreSQL workflow explicitly deny that role all table privileges on `broker_event_quarantine`. A row-security policy without a table grant is inert and misleading; granting SELECT to make it usable would broaden customer access without a product requirement. The safe choice is to keep customer runtime denied and omit the unused policy.

The R120 reconstruction workflow now removes that dormant policy from the reconstructed migration before Alembic runs and asserts that the policy is absent. It still verifies that customer runtime has no SELECT/INSERT/UPDATE/DELETE grants and that the isolated Paper control worker has SELECT/INSERT only. The downgrade's `DROP POLICY IF EXISTS` remains harmless.

Fresh local replay after this correction:
- R238 core patch applied cleanly to a fresh source extraction.
- The customer policy was removed before migration compilation; absence assertion passed.
- R238 core, stream and customer PWA guard patches applied cleanly.
- `py_compile` passed.
- Focused backend regression suite: **78 passed, 4 subtests passed in 7.05s**.

This is a local regression result only. It does not prove live PostgreSQL migration, effective RLS behavior, two-account isolation, stale-lease denial, 50-way R238 concurrency, or hosted CI. PR #4 remains draft and unmerged; do not activate or deploy.
