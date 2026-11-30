# R120-B2-C — Owner-scoped research-family identity

Date: 2026-11-30
Branch: `ci/r120-saas-readiness`
Status: schema and private registry foundation validated on PostgreSQL 16; no customer route enabled

## Decision

The R119 research registry used `family_id` as a global primary key. Because the canonical family hash depends on the research manifest rather than the customer, two different customers registering the same protocol would collide. Adding an `owner_user_id` column alone was not enough.

B2-C changes the storage identity while retaining the canonical family identifier:

- `id`: new UUID surrogate primary key.
- `family_id`: retained canonical content hash, no longer the primary key.
- `owner_user_id`: nullable for historical/operator rows; customer rows always have an owner.
- Unique partial index `(owner_user_id, family_id)` when owner is non-NULL.
- Separate unique partial index on `family_id` when owner is NULL, retaining one legacy row per canonical family.
- Owner FK changes to `ON DELETE RESTRICT`. Automatic SET NULL would move multiple private copies into the legacy namespace and could violate legacy uniqueness or expose ambiguity. Account/user deletion therefore needs an explicit lifecycle policy.

## Implementation

Migration: `4c120c2c2026`, parent `3a120b2a2026`.

New service: `db/owned_hypothesis_registry.py`:
- registration derives the canonical family ID from its validated manifest;
- all reads include both `owner_user_id` and `family_id` predicates;
- owner must still exist, be active and have a verified email;
- same-owner retries are idempotent;
- foreign-owner and nonexistent family IDs return the same not-found result;
- no route, global registry, broker or order path is invoked.

Legacy compatibility: `db/hypothesis_registry.py` now explicitly reads/writes only `owner_user_id IS NULL`. Its legacy execution path also remains restricted to those rows. This prevents an operator/legacy code path from accidentally listing customer-private families.

## Validation

- GitHub Actions: [run 46333610836](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46333610836)
- Commit: `85229403ff42cadcfe14eadd35494af0e80f422f`
- PostgreSQL 16 full migration and targeted test gate: **76 passed, 1 warning, 0 failed**.
- Checks include the full Alembic chain through `4c120c2c2026`, pre-migration legacy family seeded with NULL owner, preservation of its canonical ID and assignment of a non-NULL surrogate ID, owner partial unique indexes, primary key change, and `ON DELETE RESTRICT`.
- Tests prove two users can hold separate records with the same canonical family ID, a single owner cannot duplicate its own family, the legacy row coexists without being visible to either owner, a foreign family is not found, inactive users fail closed, and the historical registry lists only unowned rows.
- Independent local verification: full Alembic migration through B2-C also succeeds on SQLite with a pre-existing legacy family fixture; the B2-B/C local suite reports 23 passed.
- Final inventory: 270 source files, 60 production route decorators, 23 SQLAlchemy model candidates, 0 parse errors. The review artifact contains both `tenant_repositories.py` and `db/owned_hypothesis_registry.py` (artifact ID `15338569319`).

## Not authorized by this milestone

No route dependency was changed and no customer research API is mounted. Customer sessions still cannot use the legacy research registry route. Research execution/results remain in the legacy/operator path; a tenant execution path requires a separate review. No customer portfolio, order, strategy, risk, account, or reconciliation routes are opened. No NULL legacy records are assigned to a customer. No Neon Production, deployment, Alpaca credentials, broker calls, or Live mode are involved.
