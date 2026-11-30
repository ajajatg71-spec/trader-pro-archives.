# R120-D6/E3 overlay

Date: 30 November 2026  
Overlay: `r120-d6-e3-source.tar.gz.b64`  
Archive SHA-256: `a72f9e49d83b173e1a6af1abc669fea655b3e037d4dcb8fb8e6462b571e77955`  
Installer: `install_r120_d6_e3.py`

This payload is applied only to the workflow's reconstructed disposable source tree. It adds:
- D6 AES-256-GCM in-memory export envelope, strict schema/owner checks and ciphertext-only integrity manifest.
- E3 PII-free worker heartbeat model, service, stale detection and additive Alembic migration `8e120e3a2026`.
- Model/migration index alignment, focused D6/E3 regression tests and heartbeat integration in the email worker.

Expected CI gates: PostgreSQL 16 and 18 migration head, control-plane grants, heartbeat table schema/constraints/index, focused D6/E3 tests, static inventory and sanitized source artifacts.

No Neon branch, production service, real email provider, broker or order is modified or used by this overlay.
