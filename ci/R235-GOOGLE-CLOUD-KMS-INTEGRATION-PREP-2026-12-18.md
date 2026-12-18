# R235 — Google Cloud KMS integration preparation (18 December 2026)

## Decision and safety boundary

Selected provider: Google Cloud KMS. Monthly spend ceiling: EUR 0.

This increment prepares a provider adapter and test contract only. It does **not** create a Google Cloud project, enable billing or APIs, create a CryptoKey/service account, issue credentials, deploy a worker, change Neon, connect Alpaca, or submit Paper/Live orders. No cloud API call is made by CI tests.

## Compatibility with the existing Trader Pro contract

The runtime factory contract is:

- `TRADER_CUSTOMER_PAPER_KEY_MANAGER_FACTORY=services.google_cloud_kms:create_key_manager`
- `TRADER_CUSTOMER_PAPER_KMS_GCP_KEY_NAME=projects/<project>/locations/<location>/keyRings/<ring>/cryptoKeys/<key>`

The factory receives only the immutable `TRADER_CUSTOMER_PAPER_KMS_*` environment subset from `customer_paper_runtime.py`. It does not receive Alpaca credentials, database DSNs, or unrelated application environment values.

The adapter implements the required methods:

- `generate_data_key(encryption_context=...)`: generates a fresh 32-byte DEK in process memory, wraps it using Cloud KMS `cryptoKeys.encrypt`, and returns plaintext DEK, wrapped DEK bytes, and the exact CryptoKeyVersion resource name returned by Google.
- `decrypt_data_key(wrapped_data_key=..., key_version=..., encryption_context=...)`: checks that the stored version belongs to the configured CryptoKey, then calls `cryptoKeys.decrypt` with the same canonical JSON encryption context as authenticated additional data (AAD). Google selects the historical key version embedded in the ciphertext.

The context is serialized deterministically (sorted keys, compact JSON), and limited to 8 KiB to remain within the HSM AAD bound. The customer account UUID, broker, environment and purpose are authenticated as AAD. Changing the account context must make decryption fail.

The adapter uses Application Default Credentials through the Google client library and explicitly rejects Google service-account private-key JSON credentials. Attached workload identities and external-account federation remain supported. The actual runtime principal must still be verified from the deployed worker before activation. Provider errors propagate to the existing fail-closed runtime boundary.

## Workload identity and IAM design — not provisioned

Preferred identity when the worker eventually runs on Google Cloud: a dedicated user-managed service account attached to the worker VM/workload, with Application Default Credentials. Do not create or distribute a service-account key.

Grant only key-level encrypt/decrypt access to the exact CryptoKey (predefined `roles/cloudkms.cryptoKeyEncrypterDecrypter`, or a custom role containing only `cloudkms.cryptoKeyVersions.useToEncrypt` and `cloudkms.cryptoKeyVersions.useToDecrypt`). Do not grant Owner, Editor, project-wide KMS administration, key creation, key destruction, or IAM administration to the runtime identity. Keep key administration and runtime use as separate principals.

If the final worker runs outside Google Cloud, evaluate Workload Identity Federation against its actual host identity provider; do not substitute a long-lived service-account key.

## Cost gate — strict EUR 0

Cloud KMS requires a billing account. The published software-key price is approximately USD 0.06 per active key version per month; cryptographic operations are USD 0.03 per 10,000. The published free allowance (100 active key versions and 10,000 cryptographic operations monthly) is limited to keys created using Cloud KMS Autokey. Autokey provisions CMEKs for a documented list of Google-managed resource types (for example Cloud Run services, Compute Engine disks and Secret Manager secrets); it does not document a generic application-level DEK wrapping integration. Therefore this adapter's direct `cryptoKeys.encrypt/decrypt` use cannot be assumed eligible for the Autokey allowance.

Therefore, the selected GCP provider is architecturally compatible but **not approved for activation under a guaranteed EUR 0/month ceiling**. No billing account or cloud resource is to be enabled until a no-charge configuration is proven or the owner explicitly changes the budget. A trial credit is not treated as a permanent zero-cost guarantee.

## Runtime dependency

The adapter imports `google-cloud-kms` lazily. Add and pin the package in the actual deployment dependency manifest only when the GCP integration is approved. This branch's repository snapshot has no root dependency manifest, so this preparation does not invent or modify one.

## Tests and proof boundary

`tests/test_google_cloud_kms_adapter.py` uses an in-memory fake KMS client to check:

- 32-byte DEK generation and wrap/unwrap round-trip;
- exact AAD binding and rejection of changed account context;
- rejection of a key version from another CryptoKey;
- strict CryptoKey resource validation and explicit factory configuration.

These are adapter contract tests, **not** a live Google Cloud KMS test. The existing `scripts/probe_customer_paper_kms.py` remains the real-provider acceptance probe, and must only be run after an approved no-cost project, key and workload identity exist. Its output must show a successful round trip and rejection of altered context without printing key material.

## Remaining acceptance gates

1. Confirm a billing-free route for this exact application-level key use case; otherwise stop at EUR 0.
2. Select the actual worker host and identity mechanism (attached service account or external federation).
3. Provision a regional symmetric AES-256 CryptoKey only after explicit cost approval; separate key administrators from the runtime principal.
4. Verify key-level IAM, encryption-context isolation, rotation with old ciphertext, revocation and outage fail-closed behavior.
5. Run the existing one-shot KMS probe from the real worker identity and record sanitized proof.
6. Only then consider enabling the customer Paper services; the feature flag remains disabled by default.

## Current status

Adapter source and mocked tests prepared. No Google Cloud project, billing, key, service identity or live KMS request exists. KMS status remains **prepared / not connected / not production-ready**.


## Addendum R235.1 — offline HSM boundary and CI coverage (18 December 2026)

- Corrected the AAD size guard: the HSM maximum is **plaintext DEK + AAD ≤ 8 KiB**, not AAD ≤ 8 KiB. As the generated DEK is always 32 bytes, the adapter now rejects contexts larger than 8,160 bytes before making a provider request.
- Added an exact-boundary test (8,160-byte AAD accepted with a 32-byte DEK) and an over-boundary test (one extra byte rejected before the fake client is called).
- Added an offline Google Cloud KMS adapter contract step to .github/workflows/r120-saas-inventory.yml. The job installs the adapter and its test file into the reconstructed source, compiles them, and runs the fake-client contract suite. Trigger paths now include the adapter, tests and this report.
- Added three offline credential-envelope cases to the existing R217 test payload: old envelope remains readable after switching from key version v1 to v2; generation failure creates no credential envelope; decryption failure is redacted and fails closed.
- Local targeted replay on the available reconstructed source copy, with the exact current adapter and test files: **42 passed** across Google Cloud adapter, ADC policy (static service-account rejection and federated-credential acceptance), R220 runtime-factory and R217 credential-envelope suites. This is a local mocked test result, not a GitHub Actions or live-provider result.

- Added ADC mock tests verifying that static service-account private-key credentials are rejected, while an external/federated workload credential is accepted through google.auth.default with the cloud-platform scope. These are credential-selection unit tests only; they do not prove a real Google service identity.
- The commits use [skip ci] so this pass does not launch GitHub Actions compute under the strict €0 constraint. The latest recorded green run #50195763483 predates this R235 adapter test integration and does not validate the current added step.
- No ADC lookup, Google API call, billing operation, KMS key creation, real service identity, Neon operation, Alpaca call, deployment or Paper service activation occurred. The feature flag remains disabled by default.

**Current acceptance status:** contract and adapter source present; offline tests locally green and now wired into CI; Google workload identity still unverified; live KMS round-trip/rotation/revocation/outage tests not run; monthly spend remains €0.
