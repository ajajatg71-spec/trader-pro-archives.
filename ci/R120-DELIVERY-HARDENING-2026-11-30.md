# R120 — durcissement de livraison et validation multi-PostgreSQL

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
Statut initial : **correctifs ajoutés à la branche de travail ; validation CI déclenchée par ce commit en attente**.

## Constat vérifié sur l'artefact source R120 #133

L'archive de revue contenait des fichiers `.orig`, un `history.jsonl` de journal de test et un cache TypeScript `.tsbuildinfo`. Le guide `DEPLOY.md`, le `README.md` et `scripts/start_postgres.sh` indiquaient de copier `.env.example`, mais ce fichier était absent de l'arbre source reconstruit.

## Correctifs apportés

1. Un modèle `.env.example` sans secret réel est ajouté au paquet source reconstruit. Toutes les variables interpolées par `compose.yaml` sont présentes. Les options customer API/lifecycle/email restent explicitement désactivées.
2. Compose transmet les options du cycle de vie client et les keyrings uniquement par variables d'environnement ; aucune clé n'est fournie par le modèle.
3. Le prévol de configuration du modèle est testé avec des identifiants synthétiques générés pendant la CI ; aucune clé Alpaca réelle n'est utilisée.
4. L'assemblage de l'archive de revue se fait dans un répertoire temporaire nettoyé. Les fichiers `.orig`, `history.jsonl`, `.tsbuildinfo`, les vrais fichiers `.env` et les variantes locales `.env.*` sont retirés. Seul `.env.example` est conservé. Une vérification de contenu d'archive échoue si un artefact interdit subsiste.
5. Le workflow R120 exécute la même reconstruction, chaîne Alembic, provisionnement de rôle client, RLS et suite ciblée sur PostgreSQL 16 et 18 via deux services CI éphémères. Les noms d'artefacts sont distincts par version.

## Contrôles locaux effectués avant CI

- Contrat variables Compose / modèle : toutes les variables interpolées sont présentes.
- API client, cycle de vie et livraison email : désactivés par défaut.
- `scripts/deployment_preflight.py` : passe avec valeurs synthétiques distinctes et un DSN PostgreSQL de test cohérent.
- Patch Compose : appliqué sur une copie de travail et parsing YAML réussi.
- Aucun calcul financier V1, poids, seuil de risque ou règle broker n'a été modifié.
- Aucun Neon, secret réel, fournisseur email, compte broker ou ordre n'a été utilisé.

## Portes toujours ouvertes

- La réussite de la matrice PostgreSQL 16/18 doit être confirmée par le workflow après ce commit.
- Neon reste une validation séparée ; aucune migration n'est appliquée à sa branche clone.
- D6 reste un générateur JSON interne : réauthentification, endpoint authentifié, export chiffré/téléchargement éphémère, registre de rétention et approbation juridique ne sont pas livrés.
- E3 et F restent ouverts : observabilité persistante/dashboards/alertes, heartbeat et supervision du worker, KMS/rotation, restauration hébergée, revue manuelle et tests d'abus/charge/rollback.
- Aucun email réel, aucune connexion Alpaca depuis l'application, aucun ordre Paper/Live et aucun déploiement public ne sont réalisés par ce lot.

