# R120-D — conception du cycle de vie des comptes clients

Date : 30 novembre 2026  
Statut : spécification ; aucune inscription publique n'est activée.

## Socle existant confirmé

Les tables `users` et `user_sessions` existent déjà. L'authentification C2 exige une identité active et vérifiée, utilise Argon2id, des sessions opaques stockées sous forme d'empreinte, une expiration inactive/absolue, un cookie Secure/HttpOnly/SameSite Strict, une protection CSRF et un limiteur persistant fail-closed.

Le lot D1/D2 ajoute le registre de jetons à usage unique et l'outbox chiffrée. Aucun fournisseur email ou gestionnaire de secrets n'est encore provisionné.

## Parcours et règles

| Parcours | Règle de sécurité |
|---|---|
| Inscription | Crée une identité `pending_verification` ; ne crée pas de session utilisable |
| Vérification email | Jeton aléatoire, HMAC en base, durée maximale 24 h, consommation atomique exactement une fois |
| Récupération mot de passe | Réponse générique pour email existant/inconnu, jeton 20 min maximum, changement Argon2id et révocation de toutes les sessions |
| Suspension | Refus immédiat de session, incrément de `credential_version`, révocation des sessions et jetons actifs |
| Export | Export strictement propriétaire, court, non devinable, sans secret broker ni données opérateur |
| Suppression | État `deletion_pending`, blocage d'accès et révocation immédiate ; aucune suppression en cascade non documentée |

## Stockage des jetons

`customer_action_tokens` conserve un identifiant, l'utilisateur, la finalité, le HMAC du secret, la version de clé, création, échéance, consommation et révocation. Aucun token brut n'est stocké. Les nouveaux jetons révoquent les précédents de même finalité. La contrainte partielle PostgreSQL empêche deux jetons actifs simultanés pour un même utilisateur/finalité.

La consommation s'effectue par une mise à jour conditionnelle en base et non par un schéma lecture-puis-écriture. Le test de concurrence doit prouver qu'une seule transaction sur deux réussit.

## Livraison des emails

Le message contenant le lien et le secret est chiffré AES-256-GCM avant persistance dans `customer_email_outbox`. Les clés sont versionnées et proviennent d'un gestionnaire de secrets hors base. L'outbox possède idempotence, réservation `SKIP LOCKED`, bail de worker avec fencing, backoff borné et dead-letter.

Le fournisseur ne doit pas être appelé dans la transaction HTTP. Un worker séparé lit les messages après commit et ne marque un message comme livré qu'avec le jeton de bail courant. Aucun token ou corps d'email n'est journalisé.

## Anti-énumération et anti-abus

Les demandes de vérification/récupération doivent rendre un statut et un corps identiques que l'adresse existe ou non. Les tentatives sont limitées par IP, compte et paire IP/compte via le limiteur persistant existant ; tout échec du stockage entraîne un refus fermé. Les logs n'incluent ni email complet, token, cookie, secret, contenu d'email, ni portefeuille.

Les liens ne doivent pas transporter les tokens en query string. Pour un parcours navigateur, utiliser un fragment lu côté client, effacé immédiatement, puis transmettre le jeton dans le corps d'un POST JSON sous protection Origin/CSRF.

## Conservation et suppression

Le modèle de données utilise des clés étrangères `RESTRICT` ; une suppression SQL en cascade serait incorrecte. Avant D5, une politique doit décider la conservation des ordres, fills, audits, journaux de sécurité, factures et preuves de transactions, ainsi que l'anonymisation éventuelle et les délais de purge des sauvegardes. Aucun propriétaire de ligne legacy `NULL` ne doit être inféré.

## Blocages à lever avant activation publique

1. Choisir et provisionner un fournisseur email transactionnel et le domaine expéditeur.
2. Provisionner KMS/secret manager pour les peppers HMAC et clés AES-GCM versionnées.
3. Développer et tester le worker de livraison, son idempotence fournisseur et son traitement dead-letter.
4. Mettre en place les routes signup/verification/recovery derrière un contrôle d'activation explicite, puis tester l'anti-énumération, CSRF, limites, replay et concurrence.
5. Valider juridiquement les durées de conservation, export et suppression ; effectuer une revue sécurité et confidentialité indépendante.

Aucune de ces étapes ne permet d'activer le mode Live ni de soumettre un ordre broker.
