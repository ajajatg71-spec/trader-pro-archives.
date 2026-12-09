# Trader Pro 2.0

Projet de refonte institutionnelle du moteur Trader Pro V1 vers une architecture modulaire, PostgreSQL, moteur de marché/quantitatif/stratégies/risque/exécution et interface React/PWA.

## État de référence

- **État de référence vérifié le 9 décembre 2026 :** [rapport maître d'audit, preuves, déduplication et blocages](ci/TRADER-PRO-2.0-CURRENT-STATE-2026-12-09.md).
- **Historique des 12 phases au 1 décembre 2026 :** [rapport global historique conservé](ci/TRADER-PRO-2.0-GLOBAL-STATUS-2026-11-30.md).
- **Architecture SaaS et sécurité :** [R120 — architecture, décisions et portes de sortie](ci/R120-SAAS-READINESS-ARCHITECTURE.md).
- **Revue de routes :** [R120-C — classification et limites de sécurité](ci/R120-C-ROUTE-SECURITY-REVIEW.md).
- **Prévol de déploiement client :** [R120-B2-G — rapport de validation](ci/R120-B2-G-DEPLOYMENT-PREFLIGHT.md).
- **Cycle de vie client :** [R120-D — conception](ci/R120-D-ACCOUNT-LIFECYCLE-DESIGN.md), [D1/D2 — jetons et outbox chiffrée](ci/R120-D1-D2-IMPLEMENTATION.md), [D3/D4/D5 — routes, worker et transitions](ci/R120-D3-D4-D5-LIFECYCLE.md) et [D6 — export et suppression contrôlée](ci/R120-D6-EXPORT-AND-DELETION-DESIGN.md).
- **Dernière mise à jour D6/E3 :** [ledger d'export D6, rôle worker dédié, RLS et adaptateur SIGTERM/SIGINT, validation #274](ci/R120-D6-E3-INCREMENT-2026-11-30.md).
- **Restauration et frontend :** [R120 #160 — PG16/18, sauvegarde/restauration complète, 23 tests React/PWA par version](ci/R120-R160-RESTORE-FRONTEND-VALIDATION-2026-11-30.md).
- **Dernière progression parallèle :** [R165 — sécurité des routes, supervision worker et export D6](ci/R120-R165-THREE-TRACKS-2026-12-01.md).
- **Observabilité :** [R120-E1 — readiness et logs sûrs](ci/R120-E1-READINESS-AND-WORKER-LOGGING.md) et [R120-E2 — santé de l'outbox et runbooks](ci/R120-E2-OUTBOX-HEALTH-AND-RUNBOOKS.md).

## Preuve CI de référence

- [R120 run #473 — PostgreSQL 16/18/19, isolation synthétique du holdout et namespace Linux](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48213645303) : cinq jobs terminés avec succès ; PostgreSQL 19 est un canari expérimental.
- Le canari frontend Node 26 / React 19.3 / Vite 8.4 / TypeScript 7 est réussi dans la lane PG18.
- Réserve à lire séparément : l'étape Neon facultative du run #473 a échoué au précontrôle DSN ; aucune connexion ni migration n'a eu lieu. Le runner a été réaligné sur la tête R205 et l'appel Neon est maintenant manuel uniquement.

Branche active : `ci/r120-saas-readiness`. Les travaux restent isolés dans la PR brouillon #1 vers `main`.

Preuve CI courante : **R120 #473 — PG16, PG18, PG19, isolation synthétique du holdout et namespace Linux SUCCESS**. La validation Neon distante reste distincte et non validée. Le résultat ne signifie pas que le service client, le worker email ou l'export D6 sont déployés en production.

## Frontières de sécurité non négociables

- Ne pas fusionner la PR ni modifier `main` sans décision explicite distincte.
- Ne pas modifier Neon Production pendant les validations.
- Garder `TRADER_CUSTOMER_API_ENABLED=false` tant que le déploiement réel, les secrets et le proxy de confiance n'ont pas été validés.
- Alpaca Paper uniquement ; aucun ordre de trading n'est couvert par R120.
- Le mode Live reste désactivé et hors du périmètre actuel.

## Règle de reprise

Lire le rapport global daté et les preuves CI avant toute intervention. Ne pas rejouer une phase déjà validée sans régression ou changement de code justifié. Les résultats d'un environnement CI jetable ne doivent jamais être présentés comme une validation de production.
