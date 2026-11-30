# R120-D3 / D4 / D5 — cycle de vie client, worker email et transitions

Date : 30 novembre 2026  
Branche : `ci/r120-saas-readiness`  
Statut : **validé dans le workflow R120 #126 — 129 tests au total, 1 avertissement non bloquant, 0 échec**.

## D3 — routes de cycle de vie

Un routeur séparé sous `/api/customer-lifecycle` ajoute cinq parcours :

| Route | Fonction |
|---|---|
| `POST /signup` | Crée une identité `pending_verification`, sans session utilisable |
| `POST /email/verification-request` | Réémission de vérification, réponse générique |
| `POST /email/verify` | Consomme atomiquement le jeton et active une adresse valide |
| `POST /password-recovery/request` | Réponse générique pour une identité connue ou inconnue |
| `POST /password-recovery/complete` | Change le hash Argon2id, incrémente `credential_version`, révoque toutes les sessions |

Contrôles :
- drapeau `TRADER_CUSTOMER_LIFECYCLE_ENABLED` absent/faux par défaut ; aucune route montée ;
- nécessite aussi `TRADER_CUSTOMER_EMAIL_DELIVERY_READY=true`, une origine HTTPS canonique et les keyrings versionnés HMAC/AES-GCM ;
- utilise la fabrique de sessions du plan de contrôle et le limiteur persistant existant ; échec du limiteur = refus fermé ;
- vérifie transport HTTPS et Origin exacte ; réponses génériques pour prévenir l'énumération ;
- mots de passe hachés via Argon2id ; jetons bruts uniquement dans le payload email chiffré ;
- liens avec jeton dans un fragment URL (`#token=`), pas en query string ; le client web devra effacer le fragment après lecture.

## D4 — worker de livraison

`customer_email_worker.py` est indépendant du routeur. Il :
- réserve les messages chiffrés avec le bail/fencing existant et `SKIP LOCKED` ;
- déchiffre en mémoire seulement et vérifie que le compte est encore éligible ;
- transmet une clé d'idempotence au fournisseur injecté ;
- marque succès, retry ou dead-letter uniquement avec le jeton de bail actuel ;
- n'enregistre jamais le texte d'exception du fournisseur, qui pourrait contenir email, URL, jeton ou secret.

La livraison est **at-least-once**. Le fournisseur concret devra garantir l'idempotence sur la clé fournie. Aucun adaptateur SMTP/transactionnel ni secret de fournisseur n'est inclus/configuré ; aucun email réel n'a été envoyé.

## D5 — suspension et demande de suppression

`customer_lifecycle_admin.py` fournit un service de plan de contrôle sans route publique. Un appelant doit fournir une politique d'autorisation affirmative. Les transitions permises sont :
- `pending_verification -> suspended` ;
- `pending_verification -> deletion_pending` ;
- `active -> suspended` ;
- `active -> deletion_pending` ;
- `suspended -> deletion_pending`.

Dans la même transaction, le service verrouille l'identité, incrémente `credential_version`, révoque sessions et jetons, annule les emails pending/in_progress en base, et écrit un événement d'audit. Un message déjà accepté par le fournisseur ne peut pas être rappelé. Les motifs sont des codes bornés, pas du texte libre. Aucune suppression physique n'est exécutée.

## Tests locaux

`tests/test_r120_d3_d5_lifecycle.py` : **6 passed** sur SQLite. Couverture :
1. inscription, vérification à usage unique et récupération ;
2. réponses anti-énumération ;
3. refus d'une Origin incorrecte et limiteur refusé ;
4. livraison via fournisseur simulé avec clé d'idempotence ;
5. retry fournisseur et stockage d'un code d'erreur expurgé ;
6. suspension, révocation et audit ;
7. validation du format des keyrings (scénarios regroupés en six tests).

Le workflow [R120 #126](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46490983770) réexécute les tests D1/D2 et D3/D4/D5, valide la compilation, la chaîne de migrations et les droits du rôle client sur PostgreSQL 16, puis contrôle l'inventaire statique : 294 fichiers, 72 routes, 17 montages, 25 modèles candidats, 387 sinks candidats et 0 erreur AST. **La validation CI de ce lot est acquise dans le périmètre décrit ci-dessus.** Les tests D3/D4/D5 eux-mêmes utilisent SQLite et un fournisseur simulé ; le même workflow vérifie séparément les migrations, RLS et privilèges sur PostgreSQL 16.

## Conditions avant activation réelle

- Choisir et provisionner un fournisseur transactionnel, domaine expéditeur et adaptateur réellement idempotent.
- Provisionner KMS/secret manager pour keyrings HMAC/AES-GCM, rotation et révocation.
- Déployer le worker séparément, superviser retries/dead-letter et fournir runbook/alertes.
- Tester le vrai proxy/TLS, cookies, Origin, limites multi-workers et secrets runtime dans l'hébergement visé.
- Implémenter l'interface web de vérification/récupération et effacer le fragment URL après lecture.
- Revoir export, conservation, suppression, confidentialité et obligations RGPD avant toute purge physique.

Aucun fournisseur email réel, secret de production, clé Alpaca, accès Neon Production, ordre broker ou mode Live n'a été utilisé. L'activation demeure bloquée par défaut.
