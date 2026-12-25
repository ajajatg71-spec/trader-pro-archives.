# R211 — intégration des preuves dans la branche PR #1

Date : 7 décembre 2026  
Branche : `ci/r120-saas-readiness`

## Pourquoi cette intégration

Les preuves R211 existaient sur la branche séparée `ci/r211-atomicity-holdout-isolation`, mais cette branche était divergente de la branche de la PR #1. Les contrôles n'étaient donc pas rejoués par la matrice R120 de la PR ouverte.

Cette intégration reprend les tests déjà validés, sans recopier ni modifier le moteur continu :
- 50 écrivains CAS concurrents et création concurrente sur PostgreSQL ;
- volume Docker synthétique, identité évaluateur UID 21001 et worker UID 21002 ;
- namespace Linux privé, montage noyau read-only, absence du montage dans le namespace worker/hôte ;
- conservation des preuves JSON et SHA-256 comme artefacts CI.

## Portée

Les tests PostgreSQL sont exécutés après les migrations et le contrat API R210, dans chaque lane PostgreSQL de la matrice R120. Les deux preuves d'isolation sont exécutées dans des jobs dédiés sur runners GitHub Actions éphémères.

## Limites conservées

Ces contrôles utilisent uniquement un canari synthétique. Ils ne certifient pas les volumes persistants, UID/GID, ACL et montages effectifs d'un hôte de déploiement. Aucun vrai holdout n'est ouvert ou scellé. Aucun déploiement, accès broker, ordre Paper/Live, migration Neon ou modification de `main` n'est effectué.

Le succès de cette intégration ne sera revendiqué qu'après lecture du nouveau run GitHub Actions et de chacun de ses jobs/artefacts. La CI verte ne remplace pas l'audit du véritable hôte.


## Résultat de validation — R120 run #471 (7 décembre 2026)

- Correctif de fixture PostgreSQL : création préalable de lignes synthétiques `users` et `trading_accounts` respectant les vraies clés étrangères, sans affaiblir ni supprimer les contraintes.
- Commit du correctif : `f9e63ca043af74ad65dae12bea1f03d5d51f209c`.
- GitHub Actions [R120 run #471](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/47737926871) : **SUCCESS**.
- Matrices PostgreSQL 16, 18 et 19 : toutes terminées avec succès ; PostgreSQL 19 reste un canari expérimental.
- Test R211 PostgreSQL : **2 passed sur PG16, 2 passed sur PG18 et 2 passed sur PG19** (50 writers CAS et course de création).
- Contrôles Linux namespace et volume/holdout synthétique : succès.
- La chaîne Alembic complète, backup/restore et inventaire ont terminé dans les trois lanes.

Cette preuve valide le scénario CI et le canari synthétique uniquement. Elle ne certifie toujours pas les volumes persistants, UID/GID, ACL et montages effectifs d'un hôte de déploiement ; aucun dataset holdout réel n'a été déposé ou ouvert.
