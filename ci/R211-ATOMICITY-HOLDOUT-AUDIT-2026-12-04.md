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


## Mise à jour d'exécution — 4 décembre 2026

### Atomicité PostgreSQL

Le run GitHub Actions `47261914540` est terminé avec succès :
- PostgreSQL 16 : `2 passed`, y compris la course de 50 écrivains et la création concurrente.
- PostgreSQL 18 : `2 passed`, mêmes assertions.
- Le premier run `47261758786` a échoué à la collecte à cause d'un import du moteur dépendant d'un module absent de cette branche ; le test a été corrigé pour cibler directement le repository et le run suivant est vert.

### Isolation du holdout — test synthétique ajouté

- `tests/test_r211_holdout_isolation.py` crée un volume Docker éphémère dédié contenant uniquement un canari synthétique.
- L'évaluateur UID 21001 reçoit le volume en lecture seule ; le test inspecte le montage Docker et vérifie le SHA-256 du canari.
- Le worker UID 21002 est lancé sans aucun montage ; l'absence du chemin holdout est vérifiée.
- Un test adversarial tente une lecture avec le volume présenté au worker UID 21002 et exige un refus `Permission denied`.
- Le JSON de preuve et son empreinte SHA-256 sont téléversés comme artefact CI.

**Limite non négociable :** ce test prouve le comportement d'isolation dans le runner Docker éphémère avec des données synthétiques. Il ne constitue pas une attestation de l'infrastructure de production, ni de l'existence d'un volume physique permanent dédié. Le holdout réel demeure scellé et non ouvert. Il faudra auditer le déploiement réel (volume, propriétaires/UID, ACL, montages effectifs des workers, journalisation et empreintes) avant de déclarer l'isolation de production acquise.

Aucune modification de `main`, aucune écriture Neon, aucun accès broker, aucun ordre et aucun déverrouillage Live.
