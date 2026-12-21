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
