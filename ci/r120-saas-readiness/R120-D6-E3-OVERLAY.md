# R120-D6/E3 overlay

Date: 30 November 2026  
Overlay: `r120-d6-e3-source.tar.gz.b64`  
Archive SHA-256: `16a8747959802a98967a5feb5bab0339b8bfd085dd6f9754fc2a0d8c145edf5f`  
Installer: `install_r120_d6_e3.py`

This payload is applied only to the workflow's reconstructed disposable source tree. It adds:
- D6 AES-256-GCM in-memory export envelope, strict schema/owner checks and ciphertext-only integrity manifest.
- E3 PII-free worker heartbeat model, service, stale detection and additive Alembic migration `8e120e3a2026`.
- Focused D6/E3 regression tests and heartbeat integration in the email worker.

Expected CI gates: PostgreSQL 16 and 18 migration head, control-plane grants, heartbeat table schema/constraints, focused D6/E3 tests, static inventory and sanitized source artifacts.

No Neon branch, production service, real email provider, broker or order is modified or used by this overlay.