# R236 — host attestation and KMS contract hardening (18 December 2026)

## Scope and safety

This increment is isolated on `fix/r236-holdout-attestation-kms-ci`, based on `ci/r227-worker-instance-principals`. It does not merge or modify `main`, retarget PR #1, execute a workflow, deploy a service, access Neon, call Alpaca, provision Google Cloud, or submit Paper/Live orders.

No paid service or cloud resource is activated. The monthly spend ceiling remains EUR 0.

## 1. Holdout volume attestation — code correction

The previous attestation checked only whether the path `/var/lib/trader-pro-holdout` appeared in a process mount namespace. That could miss the same Docker volume mounted at a different destination.

The v2 attestor now requires the non-secret configuration value `TRADER_PRO_HOLDOUT_VOLUME_NAME` and checks Docker inspect metadata by volume identity:
- the expected named Docker volume must be mounted exactly once;
- only `trader-pro-holdout-evaluator` may mount it;
- the evaluator must mount it read-only at `/var/lib/trader-pro-holdout`;
- the same volume mounted by a worker under any alternate destination is detected; bind aliases into the named volume's host source tree are also detected;
- a bind mount at the expected destination is not accepted as proof of the dedicated named volume;
- missing, duplicate, writable, misplaced or worker-visible mounts fail closed.

The report includes the expected volume name and mount metadata, but never raw host source paths, environment values, command lines, secrets, DSNs or logs. Source paths remain represented only by short SHA-256 fingerprints.

Local tests: **10 passed**, including alternate-path visibility, writable evaluator mount, wrong mount type, missing evaluator, duplicate evaluator mounts and invalid volume configuration.

This is still a host-attestation utility, not evidence that a real evaluator volume exists. The real host, Docker volume, ACLs and worker namespaces have not been inspected.

## 2. KMS adapter CI coverage and key-version rotation

The R229 workflow now installs `services/google_cloud_kms.py` and `tests/test_google_cloud_kms_adapter.py` into the reconstructed source, compiles the adapter, and includes its tests in the targeted CI test command.

The adapter tests now model two successive CryptoKey versions and prove that an envelope created under the old version remains decryptable after a new version becomes active, while the new envelope also round-trips. A separate fake-provider test disables the historical version and verifies that decryption fails closed while the newer version remains usable. Existing tests continue to cover AAD binding, foreign-key rejection, strict key resource validation, factory input isolation and the 8 KiB payload bound.

Local adapter/attestation validation: **21 passed** across the two targeted test files (10 host-attestation + 11 KMS adapter).

Existing R217-A credential-service tests already cover replacement of a credential envelope, audit recording and credential revocation. This is not a claim that every historical envelope has been rewrapped, nor that Google Cloud master-key rotation/revocation has been exercised against a real provider.

The KMS test client is a fake. No Google API call, ADC authentication, key creation, IAM grant or live key rotation was performed. Google Cloud KMS remains incompatible with a guaranteed EUR 0/month activation under the documented generic application-level use case.

## 3. Paper accounting reconciliation — preserved fail-closed

No remote account was queried and no ledger was modified. The required acceptance evidence remains:
- tenant-bound, independently verified opening cash/equity baseline;
- complete paginated activity and fill history with a closed high-watermark for late events;
- deterministic reconstruction of cash, fees, orders, fills, positions and corporate-action lifecycle;
- repeatable reconciliation with explicit inconclusive/fail-closed behavior when any page or event is missing.

The existing R222/R223 controls and development-account read-only snapshot do not satisfy these customer-tenant proof requirements. `reconciliation_complete` must not be asserted from the current evidence.

## 4. Physical holdout isolation — architecture gate retained

The synthetic CI volume and Linux namespace tests remain valid only as synthetic tests. A real final dataset, evaluator identity, dedicated named volume, host ACLs and proof that application/Paper workers cannot mount or read that volume are still absent.

The v2 attestor requires the final named volume to be supplied explicitly on the real host. No dataset was created, mounted, opened or evaluated.

## 5. Market-data rights — code gate retained

R229 enforces explicit provider activation, API key, license identifier, license scope and unexpired date; customer display requires `customer_display`. The R628 CI proof remains the last successful matrix proof for that entitlement code.

Signed vendor terms and exchange-level display/redistribution rights have not been inspected or approved. No provider was activated and no new market-data request was made.

## Validation and release boundary

- Local attestation + Google KMS adapter tests: **21 passed**.
- Previous R628: 5/5 jobs successful on the then-current commit. It predates this R236 branch and is not evidence that these new changes passed GitHub Actions.
- No new GitHub Actions run was dispatched, to avoid consuming potentially billable private-repository Actions minutes under the EUR 0 constraint.
- The R229 workflow change is present on this branch but awaits a cost-approved CI execution.
- No Neon, Alpaca, PostHog, Google Cloud, production host or broker state was changed.

## Remaining external acceptance gates

1. Obtain the actual deployment host and Docker access; set the expected dedicated volume name and run the v2 attestor read-only.
2. Provision and seal the final holdout only after the evaluator identity, storage ACLs and non-visibility tests are approved.
3. Obtain the customer-specific Paper opening baseline and complete event history; run the reconciliation protocol without weakening fail-closed checks.
4. Obtain signed market-data vendor/exchange rights before enabling either secondary provider.
5. Keep Google Cloud KMS disabled unless a genuinely no-charge eligible design is proven; otherwise require an explicit budget change before provisioning.

**Decision:** R236 closes the two demonstrated code/test gaps (holdout volume identity and missing Google KMS adapter CI coverage) at local-test level. It does not certify a real host, real KMS, customer Paper ledger, physical holdout or commercial data rights, and it is not production-ready.
