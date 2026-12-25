R120-B1 patch bundle
====================

The model delta is in r120-b1-identity-models.patch.
The matching Alembic revision and synthetic contract tests are stored under ci/r120-saas-readiness/payload and copied into the reconstructed source by the isolated workflow.
The migration revision is 0f120b1a2026 with parent d7e9b4a1c205.
The final version stores one unique broker credential envelope per account without a redundant secondary index.
