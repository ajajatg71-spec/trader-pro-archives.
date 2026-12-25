# R120-B1 — identity schema implementation status

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Migration: `0f120b1a2026` (parent `d7e9b4a1c205`)

## Delivered in this increment

- Additive `users` table with normalized email key, password-hash storage, account status and credential version.
- `trading_accounts` table with mandatory `owner_user_id`, Alpaca-only/Paper-only checks, provider identity uniqueness and one default account per owner.
- `broker_credentials` envelope table with ciphertext, 12-byte nonce, wrapped data key and key version. No plaintext key/secret columns.
- No changes to legacy trading tables, current login behavior, broker client, Neon or production data.
- Ten synthetic schema contract tests.

## Local validation

- Python compilation: passed.
- Full Alembic upgrade from the original base to `0f120b1a2026` on a disposable SQLite database: passed.
- Ten schema contract tests: passed.
- The model/migration comparison found one pre-existing R119 drift on `reconciliation_runs.run_id`; no R120-specific drift remained after removing a redundant broker-credential index. The existing R119 drift is not modified in this increment.

## CI validation

- Run [46324921919](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46324921919) completed successfully on isolated PostgreSQL 16 with the initial additive schema and all ten tests.
- A follow-up run validates the final index-aligned migration revision. Do not mark the final patch validated until that run is green.

## Safety boundary

This is schema foundation only. It does not create public signup, issue sessions, select a broker account, decrypt credentials, scope existing orders or enable multi-tenant access. The current shared-password/global-state application remains unavailable for customer signup until later B2/C gates pass.
