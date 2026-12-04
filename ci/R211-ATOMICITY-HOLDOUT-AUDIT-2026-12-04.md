# R211 — Audit d'atomicité concurrente et d'isolation du holdout

Date : 4 décembre 2026  
Branche auditée : `ci/r211-atomicity-holdout-isolation`

## Constat de départ vérifié

- Aucun run GitHub Actions n'était associé à cette branche au moment de l'audit.
- Le test de repository déjà présent utilise SQLite en mémoire et vérifie idempotence, compare-and-swap séquentiel et restauration. Il ne lance aucun écrivain concurrent et ne prouve donc pas l'atomicité PostgreSQL.
- Le repository utilise `SELECT ... FOR UPDATE` sur PostgreSQL, puis une mise à jour conditionnée par la révision. La création concurrente s'appuie sur la contrainte de clé primaire et transforme le conflit d'insertion en `CheckpointConflict`.
- Les tests du coffre scellé présents dans l'historique de validation R200 vérifient empreinte, permissions POSIX, retrait du staging et évaluation unique. Ces tests ne prouvent pas une séparation d'identités système ou un montage absent des workers de recherche.
- Dans cette branche, les chemins `research_v1/validation/sealed_holdout.py` et `research_v1/validation/experiment_registry.py` ne sont pas présents à la racine : les validations R200 sont rapportées dans les documents antérieurs, mais le composant n'est pas directement auditable depuis ce checkout.

## Ajouts R211

1. `tests/test_r211_postgres_atomicity.py` : 50 écrivains synchronisés par barrière, même révision attendue ; exactement un commit doit réussir et 49 doivent être rejetés. Une seconde épreuve teste la création simultanée d'un checkpoint absent.
2. `.github/workflows/r211-postgres-atomicity.yml` : exécution isolée sur PostgreSQL 16 et 18, sans DSN Neon, broker, ordre, secret de production ou modification de `main`.

## Critères de preuve

La preuve d'atomicité ne sera acquise qu'après un run GitHub Actions vert sur les deux versions, avec les assertions 1 gagnant / 49 conflits et une seule ligne persistée. Le test refuse explicitement SQLite.

## Holdout — statut et blocage

**Isolation stricte non prouvée.** Les permissions `0700/0400` ne constituent pas une frontière contre un processus privilégié exécuté sous la même identité. Avant tout scellement d'un dataset réel, il faut un volume séparé, une identité système dédiée, un montage absent des workers de recherche, une lecture seule réservée à l'évaluateur et des journaux d'accès. Aucune donnée holdout réelle n'est ouverte ni manipulée par ce patch.

## Résultat de cette intervention

Les deux contrôles concurrentiels et leur workflow sont ajoutés sur la branche R211. Le run CI n'est pas encore confirmé à la rédaction de ce rapport ; aucune preuve de réussite n'est revendiquée. Aucun changement de `main`, aucune écriture Neon, aucun accès broker et aucun déverrouillage Live.
