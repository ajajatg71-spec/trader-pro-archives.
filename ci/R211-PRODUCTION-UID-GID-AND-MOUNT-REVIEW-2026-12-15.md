# R211 — revue UID/GID, volumes et montages de déploiement

Date : 15 décembre 2026  
Source : artefact source PG18 du run R120 #506, tête de code `ecfe71c49a7957fbdda095cfacfc664aa685d76e`.  
Preuves CI synthétiques : [R120 #506](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/49396114307).

## 1. Configuration réellement présente dans le dépôt

### Image applicative

Le `Dockerfile` crée le groupe `trader` avec GID **10001**, crée l’utilisateur `trader` avec UID **10001**, puis définit `USER 10001:10001`. Le code applicatif reste root-owned ; seul `/var/lib/trader-pro` est attribué à 10001:10001 dans l’image.

Conséquence : sauf surcharge `user:` au déploiement, les services construits depuis cette image héritent de UID/GID 10001:10001. Cette déduction porte sur l’image construite, pas sur un processus observé sur un hôte.

### Services Compose

| Service | Profil | Montages déclarés | Identité/configuration observée dans le dépôt |
|---|---|---|---|
| `postgres` | par défaut | volume nommé `trader_pro_pgdata:/var/lib/postgresql/data` | image `postgres:16-alpine` ; UID runtime non épinglé par ce Compose |
| `app` | par défaut | `trader_pro_state:/var/lib/trader-pro` | image locale ; UID/GID 10001:10001 hérité du Dockerfile ; rootfs read-only ; `/tmp` tmpfs |
| `customer_app` | `customer` | aucun volume persistant ; `/tmp` tmpfs | même image/UID 10001:10001 ; broker forcé à `sim` ; rootfs read-only |
| `customer_email_worker` | `customer-worker` | aucun volume persistant ; `/tmp` tmpfs | même image/UID 10001:10001 ; rôle DB dédié fourni par variable ; rootfs read-only |

Les ports PostgreSQL, application historique et application client sont liés à `127.0.0.1`. Les services applicatifs retirent toutes les capacités Linux et définissent `no-new-privileges:true`.

Les seuls volumes nommés déclarés dans `compose.yaml` sont `trader_pro_pgdata` et `trader_pro_state`.

## 2. Finding — absence de volume de holdout dans le déploiement Compose

Le fichier `compose.yaml` ne déclare pas de service évaluateur, de service worker de recherche/stratégie ni de volume dédié au holdout final. Le volume de preuves R211 est créé uniquement dans le job CI synthétique.

Les preuves #506 ont été téléchargées et leur contenu vérifié :
- le holdout synthétique est placé dans un volume Docker local dédié ; UID 21001 lit en lecture seule ; UID 21002 n’a aucun montage et reçoit `permission_denied` ;
- le canari namespace Linux vérifie un namespace `unshare --mount` privé, le montage évaluateur read-only et l’absence du montage dans le namespace hôte.

Ces artefacts mentionnent eux-mêmes leurs limites : runner Docker éphémère, données synthétiques uniquement, aucune attestation de l’hôte de production et aucun accès au vrai holdout.

**Conclusion : le test d’isolation CI est valide dans son périmètre, mais l’isolation du holdout n’est pas encore représentée ni prouvée dans la configuration de déploiement actuelle.**

## 3. Ce que la source ne permet pas de confirmer

Aucun résultat fourni ne prouve l’état d’un hôte de déploiement réel. Il reste impossible, depuis le dépôt seul, de confirmer :
- les UID/GID effectifs des processus après démarrage et d’éventuelles surcharges Compose/orchestrateur ;
- les propriétaires, modes et ACL des répertoires sous-jacents ;
- le driver, le point de montage et la persistance réelle des volumes après redémarrage ;
- les namespaces de montage effectifs des conteneurs en production ;
- l’existence d’un montage holdout dédié, non accessible aux workers de stratégie, de backtest, de reporting ou d’administration ;
- les politiques de sauvegarde, restauration et journalisation d’accès du véritable volume.

## 4. Contrôle non destructif à exécuter sur l’hôte de déploiement

À réaliser uniquement lorsqu’un environnement de déploiement concret existe, avec un accès opérateur autorisé. Ne pas afficher les environnements, les secrets ou les DSN dans les logs/rapports.

1. Relever les conteneurs et leurs paramètres déclarés : `docker compose ps`, puis `docker inspect` sur les seuls conteneurs Trader Pro.
2. Comparer `Config.User`, `State.Pid`, `Mounts` et `HostConfig.ReadonlyRootfs` avec le Compose et le Dockerfile ; relever séparément l’identité réelle du processus par `id`/ `/proc/1/status`.
3. Pour chaque volume, relever son nom, son driver, son point de montage, sa destination conteneur, son caractère read-only/read-write et le propriétaire/mode de son chemin hôte.
4. Vérifier les montages réellement visibles depuis les namespaces des processus, pas seulement la configuration Compose ; prouver qu’un worker non autorisé ne voit pas le chemin du holdout et ne peut ni le lire ni le monter.
5. Conserver les sorties minimisées, horodatées et sans secrets, avec empreintes SHA-256 et identifiants de déploiement.

## 5. Conditions de fermeture R211

Avant de considérer le holdout final comme isolé en production :
- déclarer explicitement le stockage dédié et son propriétaire ; ne pas le placer dans `trader_pro_state` ou le volume de base de données ;
- séparer les identités de l’évaluateur final et des workers ordinaires ;
- monter le volume uniquement dans le processus évaluateur, en lecture seule ; prouver l’absence de montage dans les autres namespaces ;
- vérifier les permissions hôte, sauvegardes, restauration, audit des accès et comportement après redémarrage ;
- préserver le holdout réel scellé ; ne jamais lancer de backtest, optimisation, diagnostic ou inspection qui ouvre le dataset final avant le protocole de validation autorisé.

## 6. Décision

- **Code/image :** UID/GID applicatif 10001:10001 défini et contrôles Docker renforcés présents.
- **Compose :** deux volumes persistants déclarés (PostgreSQL et état applicatif) ; aucun volume/service de holdout dédié.
- **CI :** preuves synthétiques holdout et namespace Linux vérifiées pour le run #506.
- **Hôte réel :** non vérifié faute d’accès et d’attestation de déploiement.

Ne pas déclarer la Phase 11 ni l’isolation physique du holdout terminées. Aucun déploiement, changement de volume, de permission, de base Neon ou de flux de trading n’a été effectué par cette revue.
