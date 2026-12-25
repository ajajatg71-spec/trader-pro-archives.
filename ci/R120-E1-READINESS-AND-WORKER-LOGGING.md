# R120-E1 — readiness HTTP et télémétrie sûre du worker email

Date : 30 novembre 2026  
Statut : **validé dans le workflow R120 #127 — 131 tests réussis, 1 avertissement non bloquant, 0 échec**.

## Changements

- `GET /health` reste un contrôle de liveness du processus et de son heartbeat.
- `GET /ready` devient un contrôle de readiness distinct. Il appelle une sonde interne configurée par l'application, vérifie uniquement la disponibilité de PostgreSQL, renvoie 200/503 et ne divulgue ni DSN, ni message d'erreur, ni détail d'infrastructure.
- Si aucune sonde n'est configurée, si PostgreSQL n'est pas configuré ou si la sonde lève une exception, la réponse est 503 (`ready=false`).
- Le worker email écrit un événement de lot avec les seuls compteurs `claimed/sent/retry/dead_letter/lease_lost`. Aucun destinataire, corps, jeton, secret, réponse fournisseur ou texte d'exception n'est placé dans le log.

## Tests locaux

Le module `tests/test_r120_d3_d5_lifecycle.py` passe **8 tests** : les 6 tests D3/D4/D5, plus readiness fail-closed et absence de PII dans les compteurs du worker. La CI [R120 #127](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46492431428) est verte ; la régression complète #128 reste verte avec 133 tests et un inventaire de 296 fichiers, 73 routes, 17 montages et 0 erreur AST.

## Limites

Cette porte ne constitue pas un système complet de monitoring. Dashboards, alertes, métriques persistantes, traces, supervision du worker, health check du fournisseur email, runbooks et restauration hébergée restent dans R120-E2/E3. Le endpoint `/ready` ne vérifie que la dépendance PostgreSQL, pas la disponibilité broker ou email.
