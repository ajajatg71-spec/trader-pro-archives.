# Exécuter Alembic R120 sur la branche Neon isolée

## Cible autorisée

- Projet Neon : `trader-pro-ci-validation-2026-11-26` (`long-butterfly-24636550`)
- Branche : `trader-pro-r120-saas-validation` (`br-long-darkness-bh7m4yby`)
- Branche parent : `ci-validation` (`br-lively-salad-bhjvzcd3`)
- Endpoint de validation : `ep-wild-wildflower-bh8owxcl`
- Hôte direct attendu : `ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech`
- Base : `trader_pro_test`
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

Le runner vérifie la présence de `alembic.ini`, `alembic/env.py` et de la migration B2-C qui nécessite une exécution online.

## Exécution

Depuis un checkout du dépôt sur `ci/r120-saas-readiness` :

```bash
export TRADER_PRO_R120_VALIDATION_DATABASE_URL='postgresql+psycopg://.../trader_pro_test?sslmode=require'
python ci/neon_r120_online_migration.py
unset TRADER_PRO_R120_VALIDATION_DATABASE_URL
```

Récupérer la chaîne de connexion directement dans la console Neon pour la branche de validation ci-dessus, base `trader_pro_test`, en connexion directe (pas le pooler). Le runner impose le driver psycopg 3 explicite et `sslmode=require` ou `sslmode=verify-full` ; il refuse le driver implicite psycopg2 et les connexions sans TLS. Ne jamais la coller dans une conversation, un commit ou un journal. La variable n'est pas stockée dans le dépôt.

## Garde-fous intégrés au runner

Le script refuse de démarrer si l'hôte n'est pas exactement l'endpoint de validation épinglé, si la base n'est pas `trader_pro_test`, si PostgreSQL n'est pas en version majeure 18, si la révision initiale n'est pas exactement `f19a6c3d8b42`, si le nombre de tables publiques diffère de 17 ou si RLS est déjà activé. Il exécute ensuite la chaîne Alembic **en mode online**, indispensable à la migration de données B2-C, puis vérifie la tête `9f120e3a2026` et FORCE RLS sur les 14 tables client attendues.

Le runner n'accepte ni l'hôte Neon production, ni un autre endpoint. Il ne fait aucun downgrade automatique. Si une migration échoue, arrêter et recréer une branche de validation isolée depuis le parent contrôlé avant toute nouvelle tentative ; ne jamais corriger en exécutant un SQL manuel qui contourne Alembic.

## Après succès

Un succès de ce runner valide uniquement la migration sur cette branche de validation. Il ne constitue pas une approbation de promotion, de déploiement, de mise en service client ou de modification de la branche Neon production.
