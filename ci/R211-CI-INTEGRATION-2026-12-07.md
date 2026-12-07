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
