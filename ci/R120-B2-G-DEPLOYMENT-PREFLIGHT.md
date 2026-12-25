# R120-B2-G — prévol de déploiement et proxy de confiance

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
Commit validé : `57bb2b4201c2254a0351ade86f4ec2a3c8585648`  
Workflow : [R120 run #121](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46350103839)

## Décision

**B2-G validé en CI isolée.** Le contrôle prouve que l'application refuse une configuration client incohérente avant le montage de l'API SaaS. Il ne prouve pas que le proxy inverse, le DNS, le certificat TLS ou les secrets d'un hébergeur réel sont correctement installés.

## Contrôles de configuration implémentés

Le module `customer_deployment.py` :

- laisse l'API client désactivée lorsque le drapeau est absent ou explicitement faux ;
- refuse les valeurs de drapeau ambiguës ;
- exige une origine HTTPS canonique ;
- exige deux DSN PostgreSQL valides vers la même base et le même hôte ;
- exige le rôle exact `trader_customer_runtime`, un mot de passe d'au moins 32 caractères et des mots de passe distincts entre le plan de contrôle et le plan de données ;
- exige des IP/CIDR précis pour `TRUSTED_PROXY_IPS`, rejette le joker, les réseaux trop larges, les doublons et les listes excessives ;
- ne journalise pas les DSN ni les secrets.

Le montage FastAPI ne construit le routeur de données client qu'après opt-in explicite et injection de la fabrique de données restreinte distincte de la fabrique de sessions/authentification. Le démarrage contrôle ensuite le rôle SQL réel, les politiques et privilèges RLS ; tout échec bloque l'activation.

## Preuves R120 #121

- Configuration de prévol : sortie `PRÉVOL API CLIENT : configuration opt-in cohérente`, secrets et DSN non affichés, un réseau proxy de confiance configuré dans l'environnement de test.
- Smoke runtime : rôle PostgreSQL réel restreint, FORCE RLS et grants vérifiés, routeur construit, routes de compte en lecture seule et authentification HTTP exigée.
- Compatibilité RLS historique : connexion NOINHERIT non-superuser validée ; rôle client séparé du rôle opérateur.
- Test HTTP à deux tenants : chaque session accède à son compte Paper et à sa recherche privée ; les identifiants de comptes/ordres étrangers répondent 404.
- Suite R120 : **114 tests réussis, 1 avertissement de dépréciation non bloquant, 0 échec**.
- Migration PostgreSQL 16 complète jusqu'à `6f120b3a2026`.
- Inventaire : 286 fichiers, 67 routes, 16 montages, 23 modèles candidats, 317 sorties externes candidates, 0 erreur AST.

Artefact d'inventaire : ID `15346360188`, SHA-256 `024480cafa416d4a4f532e5f2dc66265aa1e2e292753fc1c3ebea1b916c3a157`.

## Limites non levées

- Le vrai reverse proxy et le comportement de `X-Forwarded-Proto` ne sont pas testés dans un environnement hébergé.
- La livraison et rotation des secrets de production, le provisioning réel du rôle DB, le déploiement privé, l'observabilité, les alertes et le rollback ne sont pas exécutés.
- Le contrôle CI utilise un mot de passe éphémère et un réseau de test ; ils ne sont pas réutilisables.
- Le drapeau `TRADER_CUSTOMER_API_ENABLED` reste désactivé par défaut.
- Aucun signup public, récupération de compte, facturation, appel broker, ordre, accès Neon Production ou activation Live.

## Étape suivante

R120-D : cycle de vie client (vérification email, récupération sécurisée, suspension, export et suppression avec politique de conservation). En parallèle, préparer R120-E exploitation/observabilité. Ne pas refaire les validations B1 à B2-G sans changement source justifié.
