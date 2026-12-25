# R227 — identité PostgreSQL non forgeable par instance de worker

Date : 17 décembre 2026  
Pré-requis : R225 validé par le run #50158262968 ; R226 validé par le run #50160098062.

## Problème résiduel

R225 active FORCE RLS sur `customer_worker_heartbeats` et limite la visibilité au `worker_id` porté par `app.worker_id`. Cette variable est un GUC PostgreSQL personnalisé : le même login SQL peut la modifier lui-même. R225 empêche les accès accidentels par les chemins applicatifs ordinaires, mais ne résiste pas à un processus compromis disposant du login worker partagé.

Il ne faut donc pas présenter `app.worker_id` comme une identité cryptographique ou comme une barrière contre un worker hostile.

## Architecture proposée

### 1. Rôle de groupe sans login

Conserver `trader_customer_email_worker` comme rôle de groupe `NOLOGIN`, avec uniquement les privilèges SQL nécessaires aux opérations email. Aucun secret partagé ne doit être associé à ce rôle.

### 2. Login distinct pour chaque instance orchestrée

Créer un rôle LOGIN dédié par instance, par exemple `trader_email_worker_<instance_slug>`, avec mot de passe aléatoire unique, `NOBYPASSRLS`, et membership `INHERIT TRUE` dans le rôle de groupe. Les rôles individuels ne reçoivent aucun privilège d'administration ni accès aux tables de mapping.

Le superviseur doit injecter la DSN propre à chaque instance depuis un secret manager. Les identifiants ne sont jamais construits à partir d'une entrée client.

### 3. Mapping contrôlé côté base

Créer une table de contrôle `customer_worker_principals` :

- `worker_id` clé primaire ;
- `db_role_name` nom de rôle unique ;
- `enabled`, `created_at`, `revoked_at` ;
- propriétaire migration/control-plane uniquement ;
- aucun SELECT/INSERT/UPDATE accordé au rôle worker.

### 4. Fonction d'identité SECURITY DEFINER

Créer une fonction SQL stable, `SECURITY DEFINER`, avec `search_path` fixé explicitement, qui retourne l'identifiant worker associé à `session_user` uniquement si le mapping est activé. La fonction ne prend aucun paramètre contrôlable par l'appelant.

La politique RLS devient :

`worker_id = public.current_customer_worker_id()`

La politique n'utilise plus un GUC comme source d'autorité. Même si l'application exécute `SET app.worker_id = 'autre-worker'`, PostgreSQL continue à dériver l'identité de `session_user`.

### 5. Contrats applicatifs

`record_customer_worker_heartbeat()` compare le `worker_id` fourni par le superviseur avec `current_customer_worker_id()` et échoue fermé en cas de divergence. Le code peut continuer à enregistrer l'identifiant de worker pour les journaux, mais le contrôle d'accès est dérivé de la session SQL authentifiée.

### 6. Tests de sécurité PostgreSQL

- worker A voit et met à jour uniquement A ; worker B voit uniquement B ;
- worker A tente de changer `app.worker_id` vers B : il ne voit toujours pas B ;
- worker A tente `SET ROLE trader_customer_email_worker` : `session_user` reste A et l'accès reste limité à A ;
- mapping absent, désactivé ou révoqué : aucun heartbeat visible ni écriture possible ;
- rôle worker ne peut ni lire ni modifier la table de mapping ;
- rôle opérateur conserve uniquement le SELECT de santé ;
- rôle de groupe `trader_customer_email_worker` ne peut pas se connecter directement.

### 7. Cycle de vie

Le provisionnement, la rotation et la révocation des rôles individuels sont des opérations du control-plane. La révocation doit désactiver le mapping, passer le rôle en `NOLOGIN`, terminer les sessions actives et invalider le secret dans le manager. La purge du rôle attendra la fin de la rétention des preuves d'audit.

## Conditions avant implémentation

- Choisir et configurer un secret manager/KMS ; aucun secret ne doit être stocké dans GitHub en clair ou dans les logs.
- Définir la convention de nommage et le nombre maximal de rôles d'instances.
- Confirmer le comportement de l'orchestrateur au redémarrage : une instance stable conserve son identité, un remplacement reçoit une rotation contrôlée.
- Tester le provisionnement et la révocation sur une base PostgreSQL jetable, PG16/18/19.
- Ne pas migrer Neon production ni déployer de worker réel dans cette phase.

## Décision

R227 est un design proposé, pas une implémentation. R225 reste utile comme défense en profondeur pour le chemin applicatif, mais la séparation forte entre instances attend le login SQL distinct et la fonction basée sur `session_user`. Aucun changement de code, secret, rôle hébergé ou base Neon n'est effectué par ce document.
