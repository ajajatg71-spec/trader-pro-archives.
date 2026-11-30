# R120 D6/E3 model-migration alignment

Date: 30 November 2026

The E3 heartbeat SQLAlchemy model and Alembic migration now define the same composite index `(status, last_heartbeat_at)`. The redundant single-column heartbeat timestamp index was removed from the model. CI checks the exact PostgreSQL catalog index definition on both PostgreSQL 16 and 18. The focused SQLite regression also checks the metadata index and a heartbeat check-constraint rejection.

No production database was modified. No broker or email provider was called.
