# R120 D6/E3 model-migration alignment

Date: 30 November 2026

The E3 heartbeat SQLAlchemy model and Alembic migration now define the same composite index `(status, last_heartbeat_at)`. The redundant single-column heartbeat timestamp index was removed from the model. CI checks the exact PostgreSQL catalog index definition on both PostgreSQL 16 and 18. The focused SQLite regression also checks the metadata index and a heartbeat check-constraint rejection.

No production database was modified. No broker or email provider was called.


## Preuve CI actualisée — R120 #153

Le workflow [R120 #153](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46529554312) a terminé avec succès sur PostgreSQL 16 et 18. La migration heartbeat `8e120e3a2026`, l'index composite exact `(status, last_heartbeat_at)`, les contraintes de compteurs/erreurs et les refus de privilèges du rôle client ont été contrôlés dans les deux catalogues PostgreSQL. La suite R120 ciblée complète rapporte 154 tests réussis par version. Aucun Neon ni système de production n'a été modifié.