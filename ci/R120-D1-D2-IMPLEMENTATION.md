# R120-D1 / D2 — jetons de cycle de vie et boîte d'envoi email

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
État : **validé en CI PostgreSQL 16 — run #125, 123 passed, 1 warning non bloquant**  
Migration : `7d120d1a2026`, enfant de `6f120b3a2026`.

## D1 — registre de jetons d'action

Nouvelle table `customer_action_tokens` :

- uniquement des empreintes HMAC-SHA-256 du secret aléatoire ; aucun jeton brut stocké ;
- version de clé pour permettre la rotation des peppers ;
- finalité explicitement autorisée : vérification email ou récupération de mot de passe ;
- échéance stricte, dates de consommation et révocation ;
- index partiel garantissant un seul jeton non consommé/non révoqué par utilisateur et finalité ;
- révocation des anciens jetons à chaque nouvelle émission ;
- consommation par `UPDATE ... WHERE ... RETURNING`, afin qu'un jeton ne puisse être validé qu'une fois.

Le service de vérification ne passe un utilisateur de `pending_verification` à `active` qu'après consommation atomique d'un jeton valide. Le service de récupération du mot de passe accepte uniquement un hash Argon2id, incrémente `credential_version`, révoque toutes les sessions et invalide les autres jetons d'action dans la même transaction.

Durées maximales imposées : 24 heures pour la vérification email et 20 minutes pour la récupération. Les durées plus courtes sont possibles ; les durées plus longues sont rejetées.

## D2 — boîte d'envoi email chiffrée

Nouvelle table `customer_email_outbox` :

- contenu JSON chiffré AES-256-GCM, nonce aléatoire et clé identifiée par version ;
- authentification AEAD liée à l'identifiant et à la finalité du message ;
- empreinte HMAC du contenu pour l'intégrité logique et le contrôle d'idempotence ;
- clé d'idempotence unique pour éviter la duplication d'un même message ;
- états `pending`, `in_progress`, `sent`, `dead_letter` ;
- réservation des messages dus via `FOR UPDATE SKIP LOCKED` ;
- bail à durée limitée, propriétaire de worker et jeton de fencing renouvelé à chaque réservation ;
- backoff exponentiel borné, maximum configurable de tentatives et dead-letter ;
- le worker ne peut marquer un message envoyé/échoué qu'avec son jeton de bail actuel non expiré.

Les tables de jetons et d'outbox sont explicitement interdites au rôle de données client `trader_customer_runtime`. Elles appartiennent au plan de contrôle uniquement.

## Tests ajoutés

Le nouveau module `tests/test_r120_d_account_lifecycle.py` couvre neuf scénarios :

1. stockage HMAC sans jeton brut et vérification email à usage unique ;
2. expiration stricte ;
3. révocation de l'ancien jeton à la réémission ;
4. changement du hash de mot de passe, version de credentials et révocation des sessions ;
5. chiffrement, déchiffrement, changement de version de clé et rejet d'un contenu altéré ;
6. idempotence et refus de réutilisation d'une clé avec un message différent ;
7. contrôle de bail, retry/backoff et marquage envoyé ;
8. reprise après expiration du bail et rejet de l'ancien worker ;
9. concurrence de consommation d'un jeton — exécutée sur PostgreSQL CI (ignorée localement sous SQLite).

Résultat CI #125 : la suite complète R120 a réussi avec **123 passed, 1 warning non bloquant, 0 failed**. La chaîne Alembic atteint `7d120d1a2026`, le rôle client n'a aucun privilège sur les deux tables de contrôle, et la concurrence de consommation du jeton a été exécutée dans le workflow PostgreSQL.

## Limites importantes

- Aucun fournisseur email transactionnel n'a été choisi ou configuré. L'outbox ne transmet donc aucun email dans ce lot.
- Les clés HMAC et AES-GCM sont injectées au service ; leur chargement depuis un gestionnaire de secrets, leur rotation et leur révocation opérationnelles restent à intégrer.
- Aucun endpoint public `signup`, `email/verify` ou `password-recovery` n'est exposé.
- Aucun lien de vérification ou de récupération n'est envoyé ; aucun faux succès de livraison n'est simulé.
- Aucun changement sur Neon Production, aucune clé Alpaca, aucun appel broker, aucun ordre, aucun déploiement.
- `TRADER_CUSTOMER_API_ENABLED` reste désactivé par défaut.

## Étapes suivantes

D3/D4/D5 sont maintenant implémentés dans `customer_lifecycle.py`, `customer_email_worker.py` et `customer_lifecycle_admin.py`. Leur validation locale et leur intégration dans la reconstruction PostgreSQL sont suivies dans [R120-D3/D4/D5](R120-D3-D4-D5-LIFECYCLE.md). Aucun fournisseur réel ni keyring de production n'est configuré ; le drapeau de montage reste désactivé par défaut.
