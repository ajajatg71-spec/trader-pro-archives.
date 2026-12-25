# R120 — Revue manuelle du worker email (1 décembre 2026)

## Résumé

La revue du worker a identifié un deuxième défaut de bail, distinct du timeout fournisseur corrigé dans R169 : le worker réclamait jusqu'à 10 messages en une seule transaction, puis les envoyait séquentiellement. Le bail de 120 secondes commençait pour tous les messages au moment du claim. Les messages en deuxième position et au-delà pouvaient donc perdre leur bail avant même le début de leur envoi.

## Finding R171 — claims séquentiels et durée du bail

### Scénario

- Le worker réclamait un lot de 10 messages avec un bail de 120 secondes.
- Il envoyait ensuite chaque message l'un après l'autre.
- Le contrat fournisseur permet désormais un timeout maximal de 60 secondes, mais même avec ce timeout, le message numéro 3 pouvait atteindre la fin de son bail avant que son envoi commence ; avec plusieurs appels lents, plusieurs leases pouvaient expirer simultanément.
- Le heartbeat du worker ne renouvelait pas le bail individuel des messages.
- Un autre worker pouvait alors reprendre un message déjà présent dans le lot du premier worker. Le fencing token empêche l'ancien worker d'acquitter un bail perdu, mais ne peut pas empêcher un doublon externe si le fournisseur n'applique pas réellement l'idempotence.

### Correction

Le traitement réclame désormais **un seul message à la fois**, immédiatement avant son traitement, puis réclame le suivant après la fin de l'envoi/du résultat du précédent. Le paramètre de lot reste borné à 1..100 : il représente le nombre maximal de cycles claim/send, pas un nombre de leases ouverts simultanément.

Le timeout fournisseur reste borné à 1..60 secondes et doit être strictement inférieur au bail (120 secondes par défaut). Le worker garde un heartbeat de processus pendant l'appel bloquant. La vraie garantie de timeout et d'idempotence reste à démontrer par l'adaptateur fournisseur réel.

### Régression et preuves

- Nouveau test : `test_worker_claims_each_message_only_when_ready_to_send`. Pendant l'appel fournisseur du premier message, il vérifie qu'un seul message est en état `in_progress`, puis confirme que deux messages peuvent être traités successivement.
- Patch séquentiel : `ci/patches/r120-worker-sequential-lease-claims.patch`, commit `1615b9e69ba2837e3f007736eac6b07d07a52b85` (correction du contexte de patch : `f06eb18ecba7771835a63d2173e0da67ef1b9e61`).
- Workflow : applique le patch après le contrat timeout/idempotence et inclut les tests D3-D5 dans la matrice existante ; commit `6600486073fcf1178a86f72ccc81716da6ebb3b1`.
- Validation locale combinée sur source R280 reconstruite, avec patch timeout/idempotence, claims séquentiels et HTTPS login : **117 tests ciblés réussis** en 14,99 s ; compilation Python réussie.
- Cette validation locale n'est pas une validation GitHub Actions PostgreSQL 16/18. Aucun résultat CI PG16/18 n'est revendiqué pour R171.

## État de l'adaptateur fournisseur

Aucun adaptateur email concret n'a été trouvé/configuré dans la source reconstruite. L'entrypoint exige un fournisseur externe, un contrat synchrone, une déclaration `supports_idempotency=True`, une clé d'idempotence et un paramètre timeout. Cette inspection de signature n'établit pas que le fournisseur respecte ces engagements. Le worker reste opt-in et ne doit pas être activé avant revue du code réel de l'adaptateur, tests de timeout réel, comportement de reprise après timeout ambigu et vérification de l'idempotence côté fournisseur.

## Garde-fous et suites

- Aucun fournisseur email réel, aucune clé de production, aucun worker déployé.
- Aucun changement sur `main`, aucune fusion PR, aucune migration Neon, aucun déploiement.
- Suite : obtenir un run CI PG16/PG18 lisible, vérifier l'adaptateur réel, puis valider le worker sous concurrence/arrêts/reprises avec fournisseur simulé et test de contrat fournisseur.


## R173 — monitoring worker opérateur

Un endpoint GET /api/operator/workers a été ajouté au domaine opérateur. Il expose uniquement le snapshot PII-free fourni par get_customer_worker_heartbeat_health : statuts, fraîcheur, compteurs et stale flags. L'endpoint exige le contrôle opérateur complet (HTTPS + Basic + TOTP + quota persistant), est en lecture seule et échoue en 503 générique si la base ou le lecteur manque. Patch : ci/patches/r120-operator-worker-health.patch ; workflow : 96e3c9e910a194d351e4174a228851b1e0d76a09. Validation locale combinée : **119 tests réussis**. Aucun dashboard graphique, alerting hébergé ou worker déployé n'est encore disponible.


## R175 — cloisonnement du monitoring opérateur

La route GET /api/operator/workers est maintenant explicitement ajoutée à la liste des chemins interdits sur le host client isolé. Le test de boundary couvre ce chemin ; le workflow lance ce test après application du patch. Patch opérateur étendu : 25476958804b00b435f81ea2f424cf961afd580f ; workflow : a30b66f2ed7426f884541e788a1b05c34a8dd320. Rejeu local exact des patches : **124 tests réussis**.


## R176 — observabilité de la file email

Le snapshot opérateur inclut désormais les compteurs agrégés de l'outbox : pending, in_progress, sent, dead_letter, due_pending, expired_lease et âge du plus ancien message pending. Aucune donnée destinataire ou contenu de message n'est retourné. Test ajouté pour la non-exposition PII et la détection d'un bail expiré. Patch 00292802ec811282b251ce2ea552466cfa510f15 ; workflow c15826f401557b2aefaf74b76307603d449e8199. Validation locale combinée : **125 tests réussis**.

## R180 / Compose — revue statique des montages et de l'identité effective (4 décembre 2026)

Relecture des overlays présents sur `ci/r120-saas-readiness` :
- `ci/patches/r120-worker-email-supervisor-compose.patch`
- `ci/patches/r120-customer-host-compose-mode.patch`
- `ci/patches/r120-customer-host-mount-fix.patch`

### Worker email

Le service Compose `customer_email_worker` :
- est opt-in via le profil `customer-worker` ;
- ne déclare aucun montage `volumes:` dans l'overlay du service et ne reçoit donc aucun montage holdout via cet overlay ;
- utilise `read_only: true`, un `tmpfs` limité à `/tmp` (`noexec,nosuid,size=64m`), `cap_drop: [ALL]` et `no-new-privileges:true` ;
- dépend de PostgreSQL healthy et reçoit une DSN de rôle worker dédiée, jamais la DSN admin `DATABASE_URL` selon le contrat Compose ;
- ne définit pas de champ Compose `user:` explicite. L'UID/GID numérique effectif dépend donc du `USER` de l'image Docker reconstruite et n'est pas prouvé par cet overlay.

### Hôte client isolé

Le service `customer_app` de l'overlay :
- est opt-in via le profil `customer` et force `TRADER_CUSTOMER_HOST_MODE=isolated` ;
- n'expose son port qu'en loopback hôte (`127.0.0.1`) ;
- utilise `read_only: true`, un `tmpfs` pour `/tmp`, `cap_drop: [ALL]` et `no-new-privileges:true` ;
- ne déclare pas de champ Compose `user:` explicite dans cet overlay non plus.

Le correctif `r120-customer-host-mount-fix.patch` conditionne le montage du routeur d'authentification à l'activation du mode hôte prévu et refuse le cycle de vie client si le mode isolé n'est pas déclaré. Le test AST correspondant vérifie le garde de montage dans le code ; ce n'est pas une inspection de namespaces Docker en production.

### Décision et limites

Cette revue établit uniquement les propriétés déclarées dans les overlays Compose et le garde de montage FastAPI. Elle ne prouve pas :
- l'UID/GID réellement utilisé par l'image construite, ni les propriétaires des fichiers à l'intérieur ;
- les montages hérités du Compose de base reconstruit depuis l'archive V1 ;
- les volumes persistants réels de PostgreSQL et de l'application sur un hôte ;
- les options effectives visibles dans `docker inspect`, `/proc/<pid>/mountinfo` ou l'espace de noms des processus déployés.

Le worker ne doit pas recevoir de volume partagé avec le coffre de holdout. Avant tout déploiement, vérifier dans la configuration Compose finale et dans chaque conteneur les identités effectives (`id`), l'utilisateur image (`docker image inspect`), les montages (`docker inspect`) et les options noyau dans `mountinfo`. Le gate R211 prouve maintenant un montage `ro` et un namespace privé sur CI avec un canari synthétique, mais ne remplace pas ces contrôles sur l'hôte réel.

**Aucun worker n'est déployé à ce jour ; aucun volume d'hôte ni dataset holdout réel n'a été inspecté ou monté.** Aucun changement de comportement ni activation du profil worker n'a été effectué.

