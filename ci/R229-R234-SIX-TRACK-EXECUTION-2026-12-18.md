# Trader Pro 2.0 — six workstreams opened (18 December 2026)

## Safety boundary

Work continues on `ci/r227-worker-instance-principals`. Do not merge PR #1, modify `main`, migrate Neon, provision customer credentials, submit Paper orders, or enable Live trading as part of this pass.

## 1. KMS / secret manager

**Status: Google Cloud adapter prepared and mocked tests added; no cloud project, billing, key, workload identity or live KMS connection.**

- `customer_paper_runtime.py` already requires an explicit `module:factory` KMS adapter.
- Only `TRADER_CUSTOMER_PAPER_KMS_*` settings cross the adapter boundary; legacy Alpaca and database secrets are excluded.
- Missing/incompatible adapter fails closed; no environment-key fallback exists.
- Added `scripts/probe_customer_paper_kms.py`: one-shot synthetic data-key generation/decryption, exact encryption-context round-trip, and rejection of a deliberately wrong account context. It emits status only, never key material. Its 3 local tests pass; it is not run against a real provider until the deployment supplies the approved adapter and workload identity.
- R235 adds `services/google_cloud_kms.py` and `tests/test_google_cloud_kms_adapter.py`. The adapter uses Google Application Default Credentials, rejects service-account private-key JSON credentials, wraps a random 32-byte DEK with `cryptoKeys.encrypt`, authenticates the canonical account context as AAD, stores the exact CryptoKeyVersion returned by encrypt, and decrypts through the configured CryptoKey. It rejects foreign key versions. Mocked contract tests are not a live-provider proof.
- Factory configuration prepared: `TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY=services.google_cloud_kms:create_key_manager` and `TRADER_CUSTOMER_PAPER_KMS_GCP_KEY_NAME=...`.
- The €0/month ceiling blocks activation for now: Cloud KMS requires billing; ordinary software key versions are billable, and the published free quota applies only to keys created using Autokey for supported Google-managed resource types. Google's documented Autokey integrations do not establish free eligibility for this adapter's generic application-level DEK wrapping. No billing or cloud resource is enabled.
- Detailed design and acceptance gates: `ci/R235-GOOGLE-CLOUD-KMS-INTEGRATION-PREP-2026-12-18.md`.

## 2. Real deployment host / worker / volume attestation

**Status: read-only attestation utility added; actual host not yet attested.**

- Added `scripts/attest_trader_runtime.py` and unit tests.
- It inspects only Trader Pro containers, effective UID/GID, mount namespace, read-only rootfs and mount destinations.
- It deliberately omits environment variables, command lines, logs, DSNs, credentials and raw host mount paths; source paths are represented only by short SHA-256 fingerprints.
- Run only on the real deployment host with Docker and /proc access. CI's namespace test is not a substitute for this evidence.

## 3. Alpaca Paper accounting reconciliation

**Status: strict fail-closed checks exist; complete customer ledger proof remains open.**

- R222/R223 check cash/equity/position bridge, orders/fills, fee treatment, activity taxonomy and pagination.
- The connected Paper account was queried read-only: active, USD, $100,000 cash/equity, no positions, no orders. Activity history returned one initial `JNLC +100000 USD` entry; the next page was empty.
- This is evidence for the connected development Paper account only, not a customer's tenant or an immutable opening-balance certificate.
- The normal reconciliation remains `inconclusive` until a tenant-bound opening baseline, late-event closure/watermark and complete position/corporate-action lifecycle evidence are persisted and independently checked. Do not set `reconciliation_complete=true` from the present snapshot.

## 4. Physical holdout isolation

**Status: synthetic CI proof green; real sealed dataset and separate host volume absent.**

- The existing one-shot vault fingerprints exact bytes, retires staging plaintext, enforces one evaluation claim and stores scalar metrics only.
- In CI #50195763483, synthetic Docker-volume/identity/mount isolation passed (9/9 checks) and Linux private mount-namespace isolation passed (6/6 checks).
- The actual deployment Compose does not yet declare a dedicated evaluator-only holdout volume; the real dataset, evaluator identity, host mount ACLs and worker non-visibility remain unproven.
- Next gate: create the separate evaluator/sealer storage layout and prove on the host that only the evaluator receives a read-only dataset mount. Do not inspect or generate a real final holdout until the sealed protocol is approved.

## 5. Market-data licensing / provider entitlement

**Status: implementation and PostgreSQL CI validation green; commercial rights still unverified.**

- Added `services/market_data_entitlements.py` and `tests/test_market_data_entitlements.py`.
- Massive and Twelve Data now require explicit enablement, API key, license ID, scope (`internal_research` or `customer_display`) and non-expired ISO expiry date. A key alone cannot activate a provider.
- If the customer API is enabled, `customer_display` scope is required.
- Local clean-source replay: **150 passed, 4 subtests** across Paper reconciliation, sealed holdout, KMS/runtime contracts, host attestation, entitlement, Massive and Twelve Data adapters.
- CI run [#50195763483](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50195763483) completed successfully on PostgreSQL 16, 18 and 19. R229 entitlement enforcement passed on all three. Full Alembic chain, PostgreSQL backup/restore, R210 continuous portfolio API contract, R211 50-writer CAS/concurrent creation, R219 worker RLS/fencing and R227 authenticated worker identity/anti-spoofing checks passed in each applicable matrix.
- The separate synthetic holdout isolation job, Linux mount-namespace isolation job and runner-allocation probe also passed. Modern Node 26 canary ran on PG18 and was skipped on PG16/PG19 by the workflow matrix.
- The online Neon validation step was skipped in all matrix jobs because its manual-confirmation/branch prerequisites were not met; it is not a failure and is not an online migration proof.
- A code entitlement gate does not replace signed vendor contracts or exchange-specific redistribution rights.

## 6. Neon online validation

**Status: safely blocked; no migration attempted.**

Read-only Neon inspection confirmed:
- project `trader-pro-ci-validation-2026-11-26`, ID `long-butterfly-24636550`, PostgreSQL 18;
- project active-time use is 4,172 seconds against a 3,600-second Free quota for the current period;
- the `ci-validation` and `trader-pro-r120-saas-validation` branches are archived;
- the validation branch has zero written bytes in the last reported state.

The quota resets on 1 January 2027 according to Neon metadata. The online migration requires an available validation branch, a valid direct PostgreSQL 18 DSN stored only in GitHub Actions secret `TRADER_PRO_R120_VALIDATION_DATABASE_URL`, and the explicit workflow-dispatch confirmation. Do not reactivate, upgrade, create a replacement project, or migrate without the owner's explicit decision. Production remains untouched.

## Current proof ledger

| Workstream | Current proof | Still missing |
|---|---|---|
| KMS | fail-closed factory contract and unit tests | chosen real provider, workload identity, key policy and rotation evidence |
| Host | attestation utility + synthetic CI checks | actual host output, process UID/GID, volume ownership/ACL and mount namespace |
| Reconciliation | R222/R223 tests + read-only development account snapshot | tenant opening proof, closed late-event watermark, position lifecycle ledger |
| Holdout | one-shot vault + synthetic CI isolation green | actual dataset, separate evaluator volume and host proof |
| Licensing | entitlement gate + 150 local tests + PostgreSQL 16/18/19 CI green | signed vendor rights and verified market coverage |
| Neon | read-only project/branch/quota inspection; online step skipped | restored quota/branch, valid DSN secret and manual confirmation |

## No-go conditions

- No KMS credentials, API keys, DSNs or secrets in Git.
- No raw holdout data in CI artifacts, worker mounts or logs.
- No claims of complete reconciliation without all three accounting proofs.
- No customer display or redistribution without signed license scope.
- No Neon migration while branches are archived or quota is exceeded.
- No Paper order, Live order, PR merge or production deployment.
