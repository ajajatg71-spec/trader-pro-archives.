# R120 — durcissement de livraison et validation multi-PostgreSQL

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
Statut : **matrice PostgreSQL 16/18 et paquet développeur complet validés par GitHub Actions R120 #141**.

## Constat vérifié sur l'artefact source R120 #133

L'archive de revue contenait des fichiers `.orig`, un `history.jsonl` de journal de test et un cache TypeScript `.tsbuildinfo`. Le guide `DEPLOY.md`, le `README.md` et `scripts/start_postgres.sh` indiquaient de copier `.env.example`, mais ce fichier était absent de l'arbre source reconstruit.

## Correctifs apportés

1. Un modèle `.env.example` sans secret réel est ajouté au paquet source reconstruit. Toutes les variables interpolées par `compose.yaml` sont présentes. Les options customer API/lifecycle/email restent explicitement désactivées.
2. Compose transmet les options du cycle de vie client et les keyrings uniquement par variables d'environnement ; aucune clé n'est fournie par le modèle.
3. Le prévol de configuration du modèle est testé avec des identifiants synthétiques générés pendant la CI ; aucune clé Alpaca réelle n'est utilisée.
4. L'assemblage de l'archive de revue se fait dans un répertoire temporaire nettoyé. Les fichiers `.orig`, `history.jsonl`, `.tsbuildinfo`, les vrais fichiers `.env` et les variantes locales `.env.*` sont retirés. Seul `.env.example` est conservé. Une vérification de contenu d'archive échoue si un artefact interdit subsiste.
5. Le workflow R120 exécute la même reconstruction, chaîne Alembic, provisionnement de rôle client, RLS et suite ciblée sur PostgreSQL 16 et 18 via deux services CI éphémères. Les noms d'artefacts sont distincts par version.

## Résultats CI vérifiés — run #140

- Deux jobs indépendants, PostgreSQL 16 et PostgreSQL 18 ; chacun a passé toutes ses 32 étapes.
- La version majeure réelle est interrogée par `SHOW server_version_num` et comparée à la version attendue du job.
- Chaîne de migrations Alembic jusqu'à `7d120d1a2026` validée dans chaque service.
- 14 tables FORCE RLS, grants du rôle client, protection des tables de contrôle et préservation des lignes legacy vérifiés.
- Smoke du runtime avec rôle PostgreSQL restreint et isolation HTTP entre deux tenants réussis.
- Suite ciblée R120 : 136 tests réussis, 1 avertissement de dépréciation, 0 échec sur chacune des deux versions.
- Inventaire : 298 fichiers source, 73 routes, 17 montages, 25 candidats de modèles, 400 candidats de sinks, 0 erreur AST.
- Artefact PG16 : ID `15428471840`, SHA-256 `2ea9d9232e7531b0ffdcc9d3dd4af4d8d38a128abc61298f1521d4d429589696`.
- Artefact PG18 : ID `15428019217`, SHA-256 `160a4617eeac6ed1209ef56c2d1dcbff44f5f61396c456eae59e6c271e8467fb`.
- Chaque tar interne a 437 entrées, inclut `.env.example` et exclut les artefacts de développement interdits ; son SHA-256 correspond au manifeste.
- [Run #140 — validation PG16/PG18](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46523852839).
- [Run #141 — paquet développeur complet PG16/PG18](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46524599802).
- Paquets complets : PG16 ID `15429595416`, SHA-256 `6719f5b5d33f0438d976ed044bfa28c45c7cac39f51f0b52852f797969a7c70a` ; PG18 ID `15428772025`, SHA-256 `12086cd9e988706f2849e99bb864a3b3afae960edb8a4570f9d32f7448bf8905`.
- Chaque paquet contient 565 entrées et 124 modules de tests Python ; `.env.example` présent, aucune donnée d'exécution ou clé locale.

## Contrôles locaux effectués avant CI

- Contrat variables Compose / modèle : toutes les variables interpolées sont présentes.
- API client, cycle de vie et livraison email : désactivés par défaut.
- `scripts/deployment_preflight.py` : passe avec valeurs synthétiques distinctes et un DSN PostgreSQL de test cohérent.
- Patch Compose : appliqué sur une copie de travail et parsing YAML réussi.
- Aucun calcul financier V1, poids, seuil de risque ou règle broker n'a été modifié.
- Aucun Neon, secret réel, fournisseur email, compte broker ou ordre n'a été utilisé.

## Portes toujours ouvertes

- La matrice PostgreSQL 16/18 est validée par les runs #140 et #141 ; Neon reste une validation séparée et aucune migration n'y est appliquée.
- Neon reste une validation séparée ; aucune migration n'est appliquée à sa branche clone.
- D6 reste un générateur JSON interne : réauthentification, endpoint authentifié, export chiffré/téléchargement éphémère, registre de rétention et approbation juridique ne sont pas livrés.
- E3 et F restent ouverts : observabilité persistante/dashboards/alertes, heartbeat et supervision du worker, KMS/rotation, restauration hébergée, revue manuelle et tests d'abus/charge/rollback.
- Aucun email réel, aucune connexion Alpaca depuis l'application, aucun ordre Paper/Live et aucun déploiement public ne sont réalisés par ce lot.

