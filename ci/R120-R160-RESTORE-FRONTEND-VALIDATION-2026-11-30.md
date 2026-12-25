# R120 — validation de restauration complète et contrats frontend

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
Commit de code validé par le run #160 : `c0ae5d19590fe93d79d65c12065765a7867d075b`

## Résultat principal

Le workflow [R120 #160](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531914394) a terminé avec **SUCCESS sur PostgreSQL 16 et PostgreSQL 18**. Il valide maintenant, dans les deux services PostgreSQL jetables :

- la reconstruction du paquet de base et l'installation des overlays R114, R119 et R120 avec contrôles d'intégrité ;
- la chaîne Alembic jusqu'à `8e120e3a2026` ;
- les contrôles RLS FORCE, les privilèges du rôle client, la conservation de lignes legacy et l'isolation tenant ;
- les refus de lecture des tables de contrôle client D6/E3 par le rôle `trader_customer_runtime` ;
- une sauvegarde `pg_dump`, une restauration dans une base vierge `pg_restore`, puis des assertions sur le schéma, les données legacy, l'index heartbeat et les privilèges ;
- l'inventaire statique, le modèle `.env.example` et la création des artefacts source assainis.

## Tests

| Contrôle | PostgreSQL 16 | PostgreSQL 18 |
|---|---:|---:|
| Suite ciblée R120 | 154 passed | 154 passed |
| Contrats React/PWA + R114 | 23 passed | 23 passed |
| Migration + contrôle restauration complète | Succès | Succès |
| Résultat du job | SUCCESS | SUCCESS |

Chaque suite ciblée R120 affiche un avertissement non bloquant de dépréciation lié à l'utilisation de `httpx` avec `starlette.testclient`. Les avertissements ne sont pas des échecs de test ; ils devront être traités dans une passe de mise à jour des dépendances compatible.

### Correction de la porte de restauration

Le run #155 a échoué sur une assertion de comptage arbitraire (`len(tables) >= 30`) alors que la base restaurée contenait 26 tables attendues. Les commandes `pg_dump` et `pg_restore` étaient arrivées à leur terme ; la vérification s'arrêtait ensuite sur `AssertionError: 26`.

La porte a été corrigée en listant explicitement les 26 tables requises, dont `alembic_version`, les tables de trading historiques, les tables d'identité/client et les tables de contrôle D6/E3. Les assertions indépendantes de sécurité, de privilèges, d'index, de lignes legacy et de RLS ont été conservées.

- [R120 #158](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531037044) : les deux restaurations PG16/PG18 passent après cette correction.
- [R120 #160](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46531914394) : confirmation sur le commit qui ajoute aussi le test frontend.

La correction ne remplace pas un exercice de restauration hébergé avec sauvegarde externe, rétention, chiffrement et test de reprise après incident.

## Frontend : contrat périmé remis à niveau

L'ancien `tests/test_frontend_contract.py` cherchait des fragments textuels de l'ancienne version React (espaces supprimés, ancien nom de fonction/variable et anciens noms de setters). Le code actuel a évolué : `number()` retourne `null` pour les données manquantes, `dailyTone()` distingue zéro et inconnue, `refreshCore` protège les requêtes simultanées et efface les données financières après perte de connectivité ou erreur.

Le contrôle a été corrigé pour vérifier les comportements actuels, sans modifier la logique métier, les calculs, les stratégies, le risque ni le broker. Le workflow applique ce patch de test dans sa reconstruction, puis exécute ensemble les contrats frontend courant et R114.

Résultat : **23 tests frontend/PWA réussis sur PG16 et 23 sur PG18** au run #160.

## Autres preuves historiques encore pertinentes

Le run [R119 #2 du 29 novembre](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46308194586) a validé sur PostgreSQL 16 :

- 1 081 tests de régression réussis (la suite ignorait alors l'ancien `tests/test_frontend_contract.py`, désormais couverte séparément par #160) ;
- 205 subtests réussis ;
- 14 tests ciblés d'intégration PostgreSQL, avec sauvegarde et restauration ;
- `npm ci`, `npm run typecheck`, `npm run build` et une construction Docker ;
- les routes publiques Portfolio Lab `/portfolio-lab`, `/portfolio-lab/demo` et `/portfolio-lab/analyzer`.

Ces preuves confirment le build frontend et Docker pour le code de l'interface livré avec R119. Elles ne constituent pas une recette navigateur/mobile sur un hébergement réel.

## Limites de l'inventaire et revue sécurité

Le paquet #160 contient 303 fichiers Python. L'inventaire AST produit :

- 73 routes candidates ;
- 26 candidats de modèles SQLAlchemy ;
- 423 appels/points de sortie externes candidats ;
- 17 montages de routeur ;
- zéro erreur de parsing AST.

Ces chiffres ne sont pas un audit de sécurité achevé. Les routes, modèles et sorties restent marqués `MANUAL_REVIEW_REQUIRED` : il faut encore vérifier manuellement les chemins d'exécution, les préfixes dynamiques, les graphes de dépendances, les permissions et les flux de données.

## Ce que ces validations ne prouvent pas

- aucune migration ni écriture sur Neon ;
- aucune restauration d'une sauvegarde hébergée Neon ou de production ;
- aucun déploiement du worker email, superviseur, dashboard ou alerte ;
- aucun reverse proxy/TLS réel, aucune recette hébergée ni test de charge ;
- aucun fournisseur email réel, KMS/secret manager ou rotation de clés de production ;
- aucune connexion Alpaca réelle ni ordre Paper ; Live reste désactivé ;
- aucun audit exhaustif des 73 routes et 423 sorties candidates.

## Priorités suivantes

1. **R120-F sécurité :** revue manuelle des routes, modèles et sorties ; revue d'abus, de charge, de cookies, de CSRF, de proxy/TLS et d'isolation tenant sur un hébergement de préproduction.
2. **E3 / Phase 11 :** séparer et superviser le worker réel ; identifiant d'instance orchestré ; métriques persistantes, alertes et tableaux de bord ; secrets/KMS, restauration hébergée et reprise après incident.
3. **D6 :** réauthentification, endpoint authentifié, export asynchrone, téléchargement éphémère, registre de rétention/suppression, KMS et approbations juridiques/confidentialité.
4. **Phase 12 Paper :** après configuration sûre des secrets Alpaca par l'utilisateur, commencer par une vérification strictement read-only. Tout ordre Paper nécessitera une autorisation distincte.

## Garde-fous conservés

`main` n'a pas été modifié. La PR #1 reste ouverte en brouillon. Aucune écriture Neon, aucun secret réel, aucun appel de fournisseur email ou broker et aucun ordre n'ont été utilisés par ces vérifications. Les options client/lifecycle restent désactivées par défaut.
