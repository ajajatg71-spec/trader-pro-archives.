# Trader Pro 2.0 — R119 Portfolio Lab validation record

Date: 2026-11-29
Status: **VALIDÉ EN CI — BRANCHE ISOLÉE — NON FUSIONNÉ — NON DÉPLOYÉ**

## 1. Point de départ vérifié

- Base technique reprise : R114–R118 sur `ci/r114-institutional-ui`.
- Validation complète de cette base : PostgreSQL 16 et 18, régressions Python, TypeScript/Vite, Docker et smoke test du volume persistant.
- R119 a été ajouté sur `ci/r119-public-portfolio-lab`, sans modifier `main`.
- HEAD testé par la CI R119 : `121cbdf17be33ad506654ff2f6b8006b1133af4c`.
- HEAD actuel de la branche après nettoyage de deux fragments de transfert inutilisés : `a8114830f16f06a4c77b0cbbd7cbcd33712aaa79`. Ces deux derniers commits ne modifient aucun code applicatif ni configuration du workflow.

## 2. Périmètre R119 livré

Réintégration de sept fichiers du parcours Portfolio Lab public :
- `/portfolio-lab` — page d'introduction.
- `/portfolio-lab/demo` — démonstrateur sur portefeuille synthétique déterministe.
- `/portfolio-lab/analyzer` — analyse CSV réalisée localement dans le navigateur.

L'analyseur ne téléverse pas le fichier sélectionné. Ce périmètre n'active aucun compte broker, aucune stratégie d'exécution et aucun ordre.

## 3. Preuves CI

Workflow : [R119 — PostgreSQL, régression, PWA et Docker](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586)

Résultat : **success**. Les 17 étapes du job sont terminées avec succès.

- Paquet reconstruit : SHA-256 vérifié avant extraction ; installation des 7 fichiers confirmée. SHA-256 du manifeste applicatif : `7cd472b6e99a268ad4c04697ff3ac7da29ba16ec076d9627f76548ea74d9a66f`.
- PostgreSQL 16.16 : migration Alembic jusqu'à `d7e9b4a1c205), 14 tests d'intégration réussis.
- Sauvegarde/restauration : comparaison en lecture seule de 19 tables, 0 vue, 21 lignes ; vérification des données et objets logiques par empreintes SHA-256.
- Régression Python : 1 081 tests réussis, 1 avertissement, 205 sous-tests réussis ; découverte unittest réussie.
- Frontend : `npm ci`, vérification TypeScript, build Vite réussis.
- Portfolio Lab JavaScript : 13 tests réussis, 0 échec.
- Docker : image `trader-pro:r119-validation` construite.
- Exécution : processus non-root, système de fichiers racine en lecture seule, état de santé HTTP avant/après redémarrage, volume persistant vérifié.
- Routes HTTP dans le conteneur : les trois pages répondent 200 avec contenu HTML :
  - `/portfolio-lab` — 7 371 octets ;
  - `/portfolio-lab/demo` — 21 003 octets ;
  - `/portfolio-lab/analyzer` — 30 201 octets.

Artefact : `trader-pro-r119-full-validation`, 14 861 octets, digest ZIP SHA-256 `306ce8276754dc9c8c439994206a0b7c4ff4befbcdda7dd5fb874c02a0bf541c`, ID `15328479440`, expiration 2026-12-13.

## 4. Limites et frontières de sécurité

- `main` reste sur `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`.
- Aucun merge, déploiement, accès en écriture à Neon Production ou changement de schéma sur Neon.
- Aucune clé Alpaca réelle fournie ; aucun appel broker, ordre, annulation ou modification d'ordre.
- Le résultat valide la reconstruction CI et l'exécution isolée ; il ne signifie pas que le parcours public est déployé en production.
- La révocation globale de session via `revoke_before` reste limitée au déploiement mono-instance actuel ; une architecture multi-réplicas nécessitera un stockage de session partagé et transactionnel.

## 5. Point de reprise suivant

Ne pas refaire R99 ni R113–R119. Repartir du HEAD R119 de cette branche. Le prochain lot doit être cadré comme R120 : préparation de la mise en service publique (configuration de déploiement, authentification/isolement des utilisateurs, observabilité, protection des données, parcours d'inscription et modèle économique), avec revue sécurité et conformité avant toute ouverture ou monétisation. La connexion Alpaca Paper restera un chantier séparé, après configuration explicite des clés, puis validation read-only ; le mode Live reste bloqué.
