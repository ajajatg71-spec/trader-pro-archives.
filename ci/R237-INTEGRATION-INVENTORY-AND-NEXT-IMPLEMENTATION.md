# R237 — integration inventory and implementation handoff

Date: 21 December 2026  
Branch: `fix/r236-holdout-attestation-kms-ci`  
Status: **inventory completed from GitHub branch metadata; server-side integration not yet inspected**

## Scope and safety

This report records an evidence-based inventory of the active R236 Git branch and the next implementation boundary. It does not deploy, start containers, run migrations, change Google Cloud resources, access Neon, call Alpaca, execute orders, or dispatch GitHub Actions. No CI tests were run for this inventory.

## 1. GitHub branch inventory

The recursive Git tree for `fix/r236-holdout-attestation-kms-ci` resolves to commit:

`4d5e7337e2a76d20d71b8daec229bc502310a884`

The API returned 442 tree entries and `truncated=false`.

Top-level entries are:
- `.github`
- `README.md`
- `Trader-Pro-2.0-R99-neon-cloud-preflight-2026-11-26.zip`
- `alembic`
- `ci`
- `research_v1`
- `scripts`
- `services`
- `tests`

The branch contains service modules including `services/google_cloud_kms.py`, research/backtesting modules, Alembic migration material, scripts and tests. It does **not** contain the expected deployable application entrypoint or runtime packaging at repository root: no `app.py`, `main.py`, `routers/`, `db/`, `frontend/`, `requirements.txt`, `pyproject.toml`, `Dockerfile`, `compose.yaml`, `docker-compose.yml` or `alembic.ini` was found in the complete tree.

This is consistent with the branch being a code/CI archive and evidence branch, not by itself a complete deployable application checkout.

## 2. Pull request boundary

PR #2 remains open and unmerged:
- Head: `fix/r236-holdout-attestation-kms-ci`
- Base: `ci/r227-worker-instance-principals`
- Head commit observed: `4d5e7337e2a76d20d71b8daec229bc502310a884`

Do not merge it, retarget it to `main`, or alter PR #1 as part of this integration work.

## 3. Server-side evidence and limitation

The operator's terminal screenshots establish a Google Compute Engine Debian host and show local paths `/opt/trader-pro/source-r236`, `/opt/trader-pro/original`, and `/opt/trader-pro/reconstructed-r236-audit`. They also show Docker was installed and the daemon became active. Those screenshots do not establish that the current assistant has an SSH session, nor do they prove that a Trader Pro application container is deployed.

The earlier suggested path `/opt/trader-pro/integrated-r237` is not established by the available evidence and must not be assumed to exist. The server's `/opt/trader-pro/original` tree appears to be the original application source; it must be inspected in place before choosing a merge or integration target.

## 4. Next implementation sequence

1. Inspect the existing original application tree and its package/runtime files without modifying it.
2. Compare the original application with the R236 source and reconstructed audit tree; produce a path-level ownership/diff report.
3. Identify the correct canonical application root and preserve a separate backup/worktree.
4. Integrate only missing, reviewed modules into a new isolated integration branch/directory; never overwrite the original tree.
5. Validate dependency and migration compatibility from the resulting source before considering any CI run.
6. Only after a separate cost check, request approval for any CI run that could consume private GitHub Actions minutes.

## 5. Release gates remain closed

- No live or Paper broker execution.
- No Neon migration or production database access.
- No KMS resource, API, key, IAM role or billing activation.
- No deployment, no container start/stop, no database migration.
- No GitHub Actions run dispatched during this inventory.
- No merge to `main`.

**Decision:** GitHub-side inventory is complete. The next meaningful work is a read-only comparison on the existing Google VM using the actual `/opt/trader-pro/original`, `source-r236`, and `reconstructed-r236-audit` directories. Assistant-side SSH execution is not available in this session; no server action is claimed.


## 6. Addendum — operator evidence from the VM (21 December 2026)

The operator subsequently supplied consolidated terminal output from the Google VM. The evidence changes the integration assessment:

- `/opt/trader-pro/original` and `/opt/trader-pro/reconstructed-r238` compare as **476 common files, 476 identical, 0 different**. The only R238-specific file reported is `R238-SHA256-MANIFEST.txt`.
- `/opt/trader-pro/source-r236` is a distinct source set: its comparison with `reconstructed-r238` reports only one common file (`README.md`), 411 files unique to `source-r236`, and 476 unique to `reconstructed-r238`. This is not a normal same-root working-tree diff and must not be resolved by copying either tree over the other.
- The operator's file-presence check reports the following R236 integration candidates present in `source-r236` but absent from `reconstructed-r238`:
  - `services/google_cloud_kms.py`
  - `scripts/attest_trader_runtime.py`
  - `tests/test_attest_trader_runtime.py`
  - `tests/test_google_cloud_kms_adapter.py`
  - `scripts/probe_customer_paper_kms.py`
  - `tests/test_probe_customer_paper_kms.py`
  - `services/market_data_entitlements.py`
  - `tests/test_market_data_entitlements.py`
- The earlier R238 runtime inventory also showed the full application packaging in the reconstructed tree (`app.py`, `config.py`, `requirements.txt`, `Dockerfile`, `compose.yaml`, `alembic.ini`, and `db/session.py`), while several of those runtime files are absent from the R236 source branch.

### Updated integration decision

Treat `original` / `reconstructed-r238` as the preserved full-application baseline, subject to the 476-file equality evidence. Treat `source-r236` as a separate feature/CI overlay source. The next implementation must be **selective integration** of the eight listed candidate files plus their reviewed dependencies/configuration into a new isolated worktree. Do not copy the whole R236 tree, replace the original tree, or merge the archive branch into the application root wholesale.

Before any file is transferred, inspect each candidate's imports, configuration contract, target-version compatibility, and relevant workflow changes. Keep the original and R238 baseline immutable. No migration, container operation, broker call, KMS activation, deployment, or paid CI run is authorized by this addendum.

### Current GitHub validation boundary

At the time of this addendum, PR #2 is still open, draft, unmerged, and targets `ci/r227-worker-instance-principals`. Its current head is `caece87ef9e484e4e02f2fa4e0df0b89413a0f75`. No GitHub Actions workflow run is associated with that head. The R120 workflow's push trigger lists `ci/r120-saas-readiness` and `ci/r227-worker-instance-principals`, not the R236 feature branch. Its manual dispatch can consume hosted runner minutes; therefore it remains undispatched.

**Next useful work:** perform dependency-level review of the eight candidate files against the preserved R238 application baseline, then prepare a single atomic, isolated integration change. Do not run broad or repetitive tests; select only tests that validate the integration boundary after compatibility is established.
