# Exécuter Alembic R120 sur la branche Neon isolée

## Cible autorisée

- Projet Neon : `trader-pro-ci-validation-2026-11-26` (`long-butterfly-24636550`)
- Branche : `trader-pro-r120-saas-validation` (`br-long-darkness-bh7m4yby`)
- Branche parent : `ci-validation` (`br-lively-salad-bhjvzcd3`)
- Endpoint de validation : `ep-wild-wildflower-bh8owxcl`
- Hôte direct attendu : `ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech`
- Base : `trader_pro_test`
- Rôle de connexion attendu : `trader_pro_ci` (confirmé en lecture seule sur la branche isolée ; tout autre rôle est refusé).
- État initial vérifié : PostgreSQL 18.7, Alembic `f19a6c3d8b42`, 17 tables publiques, 0 table RLS.
- Aucun endpoint actif et aucune migration R120 appliquée au moment de la préparation.

## Préparer le code source Alembic

Le dépôt GitHub contient la recette de reconstruction et les patches CI ; il ne contient pas directement le répertoire Alembic complet à la racine. Il faut donc exécuter le runner depuis un répertoire source reconstruit.

La source complète PostgreSQL 18 de R120 #280 est disponible comme artefact GitHub Actions `15442775710` du run [R120 #280](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46552837217). Après téléchargement de l'archive de cet artefact :

```bash
mkdir -p /tmp/r120-artifact /tmp/trader-pro-r120-source
unzip r120-pg18.zip -d /tmp/r120-artifact
tar -xzf /tmp/r120-artifact/r120-complete-source.tar.gz -C /tmp/trader-pro-r120-source
export TRADER_PRO_SOURCE=/tmp/trader-pro-r120-source
python -m pip install -r "$TRADER_PRO_SOURCE/requirements.txt"
```

Le runner vérifie la présence de `alembic.ini`, `alembic/env.py`, de la migration B2-C pour l'exécution online, des migrations R221 et R225, et de la migration de portefeuille continu.

## Exécution

Depuis un checkout du dépôt sur `ci/r120-saas-readiness` :

```bash
export TRADER_PRO_R120_VALIDATION_DATABASE_URL='postgresql+psycopg://.../trader_pro_test?sslmode=require'
python ci/neon_r120_online_migration.py
unset TRADER_PRO_R120_VALIDATION_DATABASE_URL
```

Récupérer la chaîne de connexion dans Neon Console pour la branche de validation ci-dessus, base `trader_pro_test`, en choisissant **Direct** (pas Pooled). L'hôte doit être exactement `ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech` — sans suffixe `-pooler` — et le rôle doit être `trader_pro_ci`. Le runner attend explicitement le schéma `postgresql+psycopg://` (driver psycopg 3) et `sslmode=require` ou `sslmode=verify-full`; il refuse l'alias pooler, le driver implicite psycopg2 et les connexions sans TLS. Le run R120 #345 a détecté le secret, mais le runner l'a refusé avant toute connexion car le DSN enregistré utilisait l'hôte pooler. Remplacer la valeur du secret GitHub existant par la DSN directe correcte. Ne jamais la coller dans une conversation, un commit ou un journal. La variable n'est pas stockée dans le dépôt.

## Garde-fous intégrés au runner

Le script refuse de démarrer si l'hôte n'est pas exactement l'endpoint de validation épinglé, si la base n'est pas `trader_pro_test`, si le rôle de connexion n'est pas `trader_pro_ci`, si PostgreSQL n'est pas en version majeure 18, si la révision initiale n'est pas exactement `f19a6c3d8b42`, si le nombre de tables publiques diffère de 17 ou si RLS est déjà activé. Il exécute ensuite la chaîne Alembic **en mode online**, indispensable à la migration de données B2-C, puis vérifie la tête courante `d225e3a12026` et FORCE RLS sur **20 tables** : les 14 tables B2-E, `customer_email_outbox`, `customer_export_jobs`, `research_continuous_portfolio_states`, `customer_paper_sync_jobs`, `customer_paper_worker_heartbeats` et `customer_worker_heartbeats`.

Le runner n'accepte ni l'hôte Neon production, ni un autre endpoint. Il ne fait aucun downgrade automatique. Si une migration échoue, arrêter et recréer une branche de validation isolée depuis le parent contrôlé avant toute nouvelle tentative ; ne jamais corriger en exécutant un SQL manuel qui contourne Alembic.

## Après succès

Un succès de ce runner valide uniquement la migration sur cette branche de validation. Il ne constitue pas une approbation de promotion, de déploiement, de mise en service client ou de modification de la branche Neon production.


## Intégration CI facultative et idempotence

Le workflow R120 vérifie systématiquement hors ligne le runner et ses garde-fous. **Il ne contacte plus Neon sur les événements push.** La tentative de migration réseau est désormais conditionnée aux trois critères cumulatifs suivants :

1. déclenchement manuel `workflow_dispatch` ;
2. entrée explicite `confirm_neon_validation_migration=true` ;
3. branche `ci/r120-saas-readiness` et lane PostgreSQL 18.

L'étape conserve `continue-on-error` afin de ne pas interrompre les validations PostgreSQL jetables indépendantes, mais une étape de synthèse écrit désormais le véritable `steps.neon_validation.outcome` dans le résumé du job. Un échec facultatif ne doit plus être interprété comme un succès Neon.

Le runner est idempotent : si la révision est déjà `d225e3a12026`, il ne relance pas Alembic ; il vérifie les **20 tables FORCE RLS** attendues, y compris les ajouts R219/R221/R225. Toute révision intermédiaire, autre base, autre hôte, mauvaise version PostgreSQL ou postflight incomplet est refusé. Une branche partiellement migrée doit être recréée depuis le parent contrôlé ; aucun SQL manuel ni downgrade automatique.

La tentative automatique du run R120 #473 a été refusée avant connexion car le secret DSN ne correspondait pas au précontrôle (`sslmode`, `host`, `database`, `username_present`, `password_present`). Aucun accès SQL ni `alembic upgrade` n'a été exécuté. L'appel réseau est maintenant manuel uniquement.

## R193 — diagnostic précis du DSN GitHub Actions (2 décembre 2026)

Le run R120 #348 (Actions run `46820296458`) a exécuté le précontrôle DSN renforcé sans divulguer la chaîne ni ses valeurs. Le diagnostic renvoie **uniquement les noms des champs en défaut** :

- `driver` : conforme — `postgresql+psycopg` est reconnu.
- `sslmode` : non conforme ou absent.
- `host` : différent de l'endpoint direct épinglé, ou absent.
- `database` : différent de `trader_pro_test`, ou absent.
- `username_present` : aucun nom d'utilisateur n'est détecté.
- `password_present` : aucun mot de passe n'est détecté.

Ce résultat est plus précis que le diagnostic R192 qui ne signalait que l'alias pooler. Il ne prouve pas quelle valeur est utilisée ; il montre que le secret actuel n'est pas une URI complète correspondant à la cible. **Ne pas remplacer ces contrôles par une connexion pooler ni les assouplir.**

Dans Neon Console, sur le projet isolé et la branche indiqués ci-dessus, sélectionner la base `trader_pro_test`, le rôle `trader_pro_ci` et le mode **Direct**. Copier la chaîne complète avec identifiant et mot de passe, puis s'assurer que sa forme est :

```
postgresql+psycopg://trader_pro_ci:<MOT_DE_PASSE_URL_ENCODE>@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require
```

Remplacer `<MOT_DE_PASSE_URL_ENCODE>` par le vrai mot de passe encodé pour une URI. Les caractères réservés du mot de passe doivent être percent-encodés. Ne pas mettre les chevrons, ne pas utiliser de valeur fictive et ne jamais envoyer cette chaîne dans le chat, un ticket ou un commit.

Le runner vérifie ensuite réellement `current_user`, PostgreSQL 18, l'hôte, la base et la révision initiale. Un DSN qui passe le précontrôle syntaxique mais échoue à l'authentification restera bloqué sans que les vérifications de sécurité soient affaiblies. L'étape est facultative au sens où elle n'est lancée que pour PG18 ; un DSN configuré mais incorrect fait volontairement échouer l'étape Neon du job PG18.

État Neon confirmé en lecture seule après le run : PostgreSQL 18.7, `trader_pro_ci`, Alembic `f19a6c3d8b42`, 17 tables publiques, 0 table avec RLS, 0 table FORCE RLS, `written_data_bytes=0`. Aucun `alembic upgrade` n'a été atteint.


## R194 — preuve CI et état Neon (2 décembre 2026)

Le run [R120 #349](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46821383919) confirme que les **17 tests de garde DSN** passent. La tentative de migration est refusée avant connexion car le précontrôle signale `sslmode`, `host`, `database`, `username_present` et `password_present` en défaut. Le driver `postgresql+psycopg` est reconnu.

La branche reste à `f19a6c3d8b42`, PG18.7, 17 tables, sans RLS et sans écriture de données mesurée. Il faut remplacer le secret GitHub par une URI **Direct complète** issue de la branche Neon isolée, avec base `trader_pro_test`, rôle `trader_pro_ci`, hôte épinglé, authentification présente et `sslmode=require` (ou `verify-full`). Ne pas assouplir les contrôles, utiliser le pooler ou partager la chaîne dans le chat.

## R195 — recontrôle en lecture seule de la cible et clarification du statut CI (5 décembre 2026)

La branche Neon `trader-pro-r120-saas-validation` (`br-long-darkness-bh7m4yby`) a été inspectée en lecture seule, via le rôle `trader_pro_ci`, sans révéler ni récupérer de chaîne de connexion :
- projet `trader-pro-ci-validation-2026-11-26` (`long-butterfly-24636550`) ;
- base `trader_pro_test`, PostgreSQL **18.7** ;
- Alembic `f19a6c3d8b42` ;
- **17** tables publiques, **0** RLS et **0** FORCE RLS ;
- `written_data_bytes=0` au niveau de la branche.

La cible est donc conforme au préflight initial. Le secret GitHub reste la seule anomalie connue : le dernier diagnostic a signalé `sslmode`, `host`, `database`, `username_present` et `password_present` en défaut, avant toute connexion. Reprendre la procédure de remplacement du secret plus haut ; ne pas partager le DSN dans le chat.

**Comportement du workflow :** l'étape Neon est volontairement configurée avec `continue-on-error: true`. Si le secret est incorrect, l'étape apparaît en échec, mais les validations CI indépendantes continuent et le job PG18 peut se terminer avec succès. Il faut donc lire séparément le résultat de l'étape `Validate isolated Neon R120 branch online` ; un job global vert ne signifie pas que Neon a été migré.

**Protection de branche :** une demande de protection native de cette branche a été refusée par Neon, car le plan `free_v3` ne prend pas en charge les protected branches (HTTP 422). La branche reste non protégée ; aucune modification de paramètre n'a été effectuée. Ne pas contourner cette restriction et ne jamais utiliser cette branche pour des données de production.



## R196 — audit du runner Neon et alignement de la tête Alembic (9 décembre 2026)

L'audit complet de la branche a révélé que le runner en ligne conservait l'ancienne tête `9f120e3a2026`, alors que le workflow R120 reconstruit désormais jusqu'à `a120c0ffee01` (checkpoint R205). Le contrôle FORCE RLS s'arrêtait aussi aux 14 tables initiales et omettait trois tables ultérieures : `customer_email_outbox`, `customer_export_jobs` et `research_continuous_portfolio_states`.

Le runner et ses tests sont alignés sur la tête `a120c0ffee01`, exigent le fichier de migration correspondant et vérifient 17 tables FORCE RLS. Le runbook est corrigé en conséquence. La validation CI de ce correctif est attendue dans le run déclenché par le commit de cette révision.

Le projet Neon de validation restait au-dessus du quota Free observé : 4 172 secondes d'active time sur la période du 1 décembre 2026 au 1 janvier 2027, contre un quota Free précédemment vérifié de 3 600 secondes. Aucun secret GitHub n'a été modifié, aucun mot de passe n'a été récupéré et aucune migration Neon n'a été lancée. Attendre la remise à zéro du quota ou décider explicitement d'un plan adapté avant une nouvelle validation réseau.


## R225 — mise à jour de la cible Alembic et de la couverture FORCE RLS (17 décembre 2026)

La vérification du source exact du run #575 a révélé que la tête Alembic du workflow n'était plus `a120c0ffee01`, mais `c221d7e4c801` (R221). L'ancien runner Neon était donc en retard et son tableau de contrôle ne couvrait pas les tables ajoutées par R219/R221. Le run #575 n'a pas exécuté l'étape Neon en ligne : elle était explicitement `skipped`, donc cette divergence n'a pas affecté les validations PostgreSQL jetables.

Le runner a maintenant été aligné sur la nouvelle tête `d225e3a12026`, qui ajoute la politique FORCE RLS R225 sur `customer_worker_heartbeats`. Le postflight attend 20 tables FORCE RLS : les 14 tables B2-E, l'outbox email, le ledger export, le portefeuille continu, la queue Paper, le heartbeat Paper et le heartbeat email. La révision initiale `f19a6c3d8b42` et le préflight de 17 tables avant migration restent inchangés.

**Ne pas lancer la migration Neon immédiatement.** Le workflow doit d'abord valider la nouvelle chaîne sur PostgreSQL 16/18/19 et les tests worker A/B. La migration réseau restera manuelle, limitée à cette branche de validation isolée et soumise à l'option explicite `confirm_neon_validation_migration=true`. Aucune DSN ni aucun secret ne doit être transmis dans le chat.
