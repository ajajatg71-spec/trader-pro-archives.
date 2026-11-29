# Trader Pro 2.0 — R115 sécurité / audit initial

Date: 2026-11-29
Base: R114 validé, branche isolée `ci/r114-institutional-ui`.

## Constat vérifié

Le routeur opérateur effectuait deux opérations distinctes avant de décider si une tentative pouvait être acceptée:
1. `operator_auth_is_rate_limited(...)` lisait le compteur persistant.
2. En cas d'échec, `record_operator_auth_failure(...)` incrémentait le compteur dans une autre transaction.

Cette séparation crée une fenêtre de concurrence: plusieurs requêtes simultanées peuvent toutes lire un compteur inférieur à cinq avant que l'une d'elles ne l'incrémente. Le dépôt contient déjà `reserve_operator_auth_attempt(...)`, qui réserve un créneau dans une transaction PostgreSQL avec verrouillage de ligne et traitement de l'insertion concurrente.

## Correctif R115 préparé

- Le routeur exige désormais la méthode de réservation atomique.
- Chaque tentative d'authentification opérateur réserve un créneau avant la vérification des identifiants/TOTP.
- La limite de cinq tentatives sur dix minutes s'applique également aux authentifications réussies, afin de borner les requêtes répétées.
- La vérification anti-rejeu TOTP sur les actions modificatrices reste inchangée.
- Aucun ordre, état de portefeuille, mode broker ou configuration Neon n'est modifié.

## Tests locaux ciblés

Commande: `python -m pytest -q tests/test_operator_router.py tests/test_order_repository.py tests/test_postgres_integration.py`

Résultat: **56 passed, 12 skipped, 10 subtests passed**. Les tests PostgreSQL marqués skipped nécessitent la base d'intégration dédiée et seront exécutés dans GitHub Actions.

Un lancement local de la suite globale a atteint 61% avant la limite de temps de l'environnement; il n'est pas comptabilisé comme réussite. La validation complète CI est requise.

## Deuxième correctif R115 préparé

- Le prévol compare maintenant le nom de base, l'utilisateur et le mot de passe de `DATABASE_URL` avec `POSTGRES_DB`, `POSTGRES_USER` et `POSTGRES_PASSWORD`.
- Les mots de passe URL-encodés sont décodés avant comparaison; aucune valeur secrète n'est affichée.
- Les secrets TOTP doivent maintenant fournir au moins 160 bits (20 octets) après décodage Base32.
- Tests locaux ciblés du prévol: **15 passed**.
- Patch: `ci/patches/r115-deployment-preflight-hardening.patch`.

## Points restant à auditer

- Rate limiting de la connexion utilisateur standard: actuellement en mémoire dans le processus, contrairement au contrôle opérateur persistant.
- Politique des secrets TOTP (longueur/entropie) et gestion des sessions après rotation.
- Scénarios de restauration PostgreSQL et redémarrage du conteneur applicatif.

## Statut

Correctif proposé dans le patch `ci/patches/r115-operator-auth-atomic-throttle.patch`. Le premier correctif est validé par les workflows PostgreSQL 16/18 et la régression/PWA/Docker. Le deuxième correctif est en attente des mêmes validations CI avant fermeture R115.
