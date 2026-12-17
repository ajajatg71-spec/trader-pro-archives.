# R120 — revue ciblée des sorties externes et secrets

Date : 17 décembre 2026  
Source : artefact source PG16 du run #575, commit `c5b2ab000f39e7418a7ca0a956ac66d3606af8f1`, digest de l'archive `bd6e5ccbf27af6b80fdc6c39a1363439840543c552906110050aed1119491ffd`.

## Tests rejoués

Les tests ciblés sur les frontières de secrets, le client Alpaca Paper, la réconciliation, l'export chiffré, l'outbox et PostHog donnent **127 passed** en local.

## Contrôles confirmés

### Alpaca Paper client

- URL API fixe en HTTPS : `https://paper-api.alpaca.markets`.
- Liste de chemins strictement en lecture seule : compte, positions, ordres, activités et fills.
- Aucun submit/cancel/replace dans l'adapter client.
- `allow_redirects=False`, délais bornés, pagination avec limites, détection d'identifiants répétés et échec fermé sur pagination incomplète.
- Vérification d'identité du compte fournisseur et de son statut avant d'accepter l'état du compte.
- Le service de provisioning vérifie l'appartenance propriétaire/compte avant l'appel réseau, puis revalide et verrouille le compte dans la transaction avant d'écrire l'enveloppe.

### Secrets broker et KMS

- Le service exige un `EnvelopeKeyManager` ; si absent, le provisioning et la résolution refusent de fonctionner.
- Les clés de données sont validées en 32 octets ; les enveloppes AES-256-GCM sont liées au compte, au broker, à l'environnement Paper et à la version de clé via le contexte/AAD.
- Les événements d'audit ne contiennent ni clé API, ni secret, ni ciphertext.
- Aucun KMS réel ni secret Alpaca n'a été configuré ou utilisé dans cette validation.

### Email et exports

- L'outbox chiffre le payload avant insertion, utilise AES-GCM, empreinte HMAC, clé d'idempotence, leases et fencing tokens.
- Aucun fournisseur email réel n'est branché ; aucun email n'a été envoyé.
- L'export D6 utilise une liste de champs autorisés, vérifie les comptes du propriétaire et exclut les hashes, sessions, tokens, credentials broker et payloads bruts.
- L'archive export est chiffrée AES-256-GCM avec AAD lié à l'utilisateur et à la version de clé.
- Il n'existe toujours pas de route HTTP, stockage durable, lien de téléchargement ou purge pour D6. La clé par export doit provenir d'un KMS/secret manager approuvé avant toute exposition.

### PostHog

- SDK optionnel, disabled par défaut ; seuls deux événements de cycle de vie service sont autorisés.
- Aucun distinct_id, user ID, account ID, PII, payload broker ou GeoIP ; propriétés à faible cardinalité avec allowlist stricte.
- Aucun token de projet configuré, donc aucune capture réelle n'a eu lieu.

## Limites et risques restants

1. La revue porte sur les sinks critiques listés ci-dessus, pas sur les 555 candidats de sorties externes de l'inventaire. La revue exhaustive reste ouverte.
2. Le provisioning et la résolution des credentials ne sont pas opérationnels sans KMS approuvé et injection de dépendances en environnement isolé.
3. Le chemin de worker email reste soumis au finding R225 : la politique basée sur `app.worker_id` protège le chemin applicatif normal mais un login SQL partagé compromis peut définir son propre GUC. Des identifiants PostgreSQL distincts par instance ou une authentification DB équivalente restent requis avant plusieurs workers non fiables.
4. Le rapprochement comptable Paper est encore inconclusif : ancre de cash d'ouverture, watermark fermé pour activités tardives et reconstruction certifiée du cycle de vie des positions restent manquants.
5. Les tests utilisent des réponses déterministes ; ils ne prouvent pas l'intégration live d'Alpaca, du KMS, du fournisseur email ou de PostHog.

## Décision

Revue ciblée positive des contrôles de secret et des principaux sinks, sans certification complète. Aucun secret réel, appel API broker réel, KMS, fournisseur email, événement PostHog, déploiement ou migration Neon n'a été utilisé.


## Finding addition — redirections HTTP à désactiver sur les fournisseurs avec credentials

La lecture plus large des sinks a identifié quatre appels qui n'imposent pas encore `allow_redirects=False` :

- `services/providers/alpaca_liquidity.py` : en-têtes `APCA-API-KEY-ID` et `APCA-API-SECRET-KEY` ;
- `services/providers/alpaca_corporate_actions.py` : mêmes en-têtes Alpaca ;
- `services/providers/twelvedata.py` : clé API dans le paramètre de requête `apikey` ;
- `notify.py` : jeton bot Telegram présent dans le chemin URL.

Le client principal `broker.py`, le vérificateur de credentials Paper, l'adapter Paper read-only et le client Massive ont déjà des contrôles de redirection plus stricts. Les quatre appels ci-dessus doivent être alignés : désactiver les redirections et refuser explicitement tout statut 3xx, car `raise_for_status()` seul ne rejette pas les réponses 3xx.

**Sévérité proposée : élevée pour les adaptateurs Alpaca/Twelve Data**, car ils transportent des credentials. Aucun appel réel ni secret de production n'a été utilisé pendant l'audit. Le correctif et les tests de redirection sont planifiés dans l'incrément R226 ; jusqu'à sa validation, ne pas injecter de secrets réels dans ces adaptateurs en production.


### État du correctif R226

Le correctif local est préparé pour les quatre appels identifiés : `allow_redirects=False`, refus explicite des statuts 300–399, messages d'erreur assainis et tests de non-suivi de redirection. Les tests ciblés correspondants donnent **41 passed**. Le patch n'est pas encore commité ni validé par GitHub Actions ; il sera ajouté après la fin de la validation R225 afin de ne pas interrompre la matrice en cours.


## R226 — patch commité, CI en cours

Le patch est maintenant commité sur la branche et appliqué par une étape dédiée du workflow. Il désactive les redirections sur les quatre appels identifiés, refuse explicitement les statuts 3xx, et teste qu'aucune réponse de redirection n'est suivie. Les tests ciblés locaux : **41 passed**. La validation CI PostgreSQL 16/18/19 est en cours dans le run #50159403747 ; aucune validation distante n'est revendiquée avant son résultat.


La première tentative CI #501594 a détecté un défaut de hunk dans le patch (offsets/contexte non alignés avec la source reconstruite) avant application ; aucun code R226 n'a été appliqué dans ces lanes. Le patch a été remplacé par le diff exact rejoué localement. Le nouveau run #50160098062 est en attente ; le statut R226 reste non validé tant que ce run n'a pas terminé.


### Résultat de l'étape R226

Dans le run #50160098062, l'étape R226 (application du patch + tests de redirection) est **success sur PG16, PG18 et PG19**. Les jobs PG16 et PG18 sont entièrement success. Le job PG19 a validé R225/R226 et termine encore la chaîne Alembic puis backup/restore ; le run global n'est pas encore déclaré vert.


### R226 — validation finale

Le run [#50160098062 — SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50160098062) a terminé **5/5 jobs success**, dont les trois lanes PG16/18/19, holdout et namespace Linux. L'étape R226 de refus des redirections et les tests associés sont verts sur les trois versions. Aucun secret ni appel fournisseur réel n'a été utilisé.
