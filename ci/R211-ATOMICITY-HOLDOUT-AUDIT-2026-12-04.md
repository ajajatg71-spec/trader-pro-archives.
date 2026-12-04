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


### Résultat final du gate R211

Run GitHub Actions : [47262189509 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47262189509)  
Commit testé : `7579a900062e1e8ac770bffaf5e45b8ae3dc920a`

- `postgres-atomicity (16)` : **2 passed**.
- `postgres-atomicity (18)` : **2 passed**.
- `holdout-isolation` : **1 passed**.
- Les trois jobs sont terminés avec la conclusion `success`.

Le premier essai du test d'isolation (`47262139476`) a détecté une divergence entre les octets du canari et son empreinte attendue. Le fixture a été corrigé pour écrire exactement les mêmes octets, puis relancé. Le run final ci-dessus contient le correctif et réussit.

Artefact de preuve synthétique : [r211-holdout-isolation-proof](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47262189509/artifacts/15807271590)  
- SHA-256 du JSON de preuve : `dc5d9549dbb0d577c7140420630ec718dcecbcd7e98da1f1eaeb4cb360a14897`
- SHA-256 de l'archive d'artefact : `4eb86a6a9afde97fed3f0d9c34167887f8a5e44d4ebb33237abca1a06515a0c1`

Le journal atteste : volume Docker dédié éphémère, lecture évaluateur UID 21001 en read-only, worker UID 21002 sans montage, et tentative d'accès inter-identité refusée. Le canari est synthétique ; aucun holdout réel n'a été lu ou évalué.

**Décision :** atomicité R211 validée en CI sur PostgreSQL 16 et 18 ; isolation synthétique validée en CI. L'isolation de production reste **non certifiée** tant que le stockage réel, les identités système et les montages effectifs des workers n'ont pas été inspectés sur l'hôte de déploiement. Aucun déploiement ou accès au holdout réel n'a été effectué.


## Extension R211 — isolation noyau Linux / namespace de montage privé

Commit de code : `5d3f07634965c03c6c4cb714af1ed40173301408`  
Run de vérification : [47263017728](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47263017728)

Le nouveau job `linux-mount-namespace-isolation` exécute un script Bash en root sur un runner Ubuntu 24.04 éphémère. Il crée deux comptes OS dédiés (UID 21001 évaluateur, UID 21002 worker), puis monte un `tmpfs` dans un espace de noms de montage privé via `unshare --mount --propagation private`.

Assertions observées dans les logs du job :
- montage `tmpfs` confirmé dans le namespace évaluateur ;
- lecture du canari synthétique et empreinte vérifiée par l'évaluateur ;
- écriture de l'évaluateur refusée ;
- lecture du worker refusée même lorsqu'il est testé dans le namespace qui contient le montage ;
- le point de montage est absent de `/proc/self/mountinfo` dans le namespace hôte/worker ;
- lecture du canari refusée depuis le namespace hôte/worker.

Le JSON a été téléchargé et son empreinte vérifiée indépendamment :
- SHA-256 JSON : `2be96cf206c3c2147257d448a4a66bd95ab47a1892421e1264721c1182df5251`
- SHA-256 du fichier manifeste : `0fc5bceba0dd42d84cd7a430d4fdbd22bf7a29c73c83ee4dd6a05f8c4742a25a`
- SHA-256 de l'archive GitHub : `5cda2c88db35093173fc21a7f3667b41c738035d1d6aa052c02b576332f6c03c`
- Artefact : [r211-linux-mount-namespace-proof](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47263017728/artifacts/15806888238)

**Portée :** cette preuve va au-delà du test Docker précédent et vérifie réellement la séparation de namespace de montage Linux sur le runner CI. Elle reste toutefois une preuve éphémère sur canari synthétique, pas une attestation de l'hôte de production ni de ses volumes persistants. Aucun dataset réel n'a été ouvert.

## Mise à jour finale — montage Linux réellement read-only (4 décembre 2026)

Le contrôle Linux a été renforcé afin de ne plus confondre un refus d'écriture par permissions POSIX avec un montage en lecture seule au niveau noyau.

Commit du script : `2d8a95b1605fa3c8c975981740d89c5cf8df0781`  
Run GitHub Actions : [47331568847 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847)

Résultats du run :
- `postgres-atomicity (16)` : **2 passed** (course CAS à 50 écrivains et création concurrente de checkpoint).
- `postgres-atomicity (18)` : **2 passed** (mêmes assertions).
- `holdout-isolation` : **1 passed** (volume Docker éphémère, identité évaluateur/worker, canari synthétique).
- `linux-mount-namespace-isolation` : **success**.

Le script Linux :
1. crée un `tmpfs` privé dans un mount namespace séparé ;
2. prépare un répertoire appartenant à l'évaluateur et accessible en écriture par les seuls droits DAC avant remount ;
3. remonte ensuite ce même volume avec les options `ro,nosuid,nodev,noexec` ;
4. lit le canari sous UID 21001 et confirme dans `/proc/self/mountinfo` la présence du drapeau `ro` ;
5. vérifie que l'évaluateur ne peut pas écrire malgré un répertoire qui serait inscriptible en mode RW ;
6. vérifie que le worker UID 21002 ne peut pas lire le canari et que le mountpoint est absent du namespace hôte/worker.

Marqueurs confirmés dans le journal :
- `NAMESPACE_VAULT_MOUNT_READ_ONLY`
- `NAMESPACE_EVALUATOR_WRITE_DENIED_BY_READ_ONLY_MOUNT`
- `NAMESPACE_WORKER_READ_DENIED`
- `HOST_WORKER_NAMESPACE_HAS_NO_VAULT_MOUNT`
- `HOST_WORKER_READ_DENIED`

Artefact Linux : [r211-linux-mount-namespace-proof — ID 15838508666](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847/artifacts/15838508666)  
SHA-256 du JSON de preuve : `eb59f3f2f9bc8ed1f1e872fcd654b9f80132fc205023ea50c8294ede061bbb60`

Artefact Docker/holdout synthétique : [r211-holdout-isolation-proof — ID 15838508682](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47331568847/artifacts/15838508682)

**Portée inchangée :** preuve reproductible sur runner GitHub Actions éphémère uniquement. Aucun volume de production, aucun hôte de déploiement, aucun holdout réel et aucune base Neon n'ont été inspectés ou modifiés. Le statut d'isolation de production reste **non certifié** jusqu'à l'audit de l'hôte réel avant déploiement.

