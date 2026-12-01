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

## Exécution

Depuis un checkout du dépôt sur `ci/r120-saas-readiness` :

```bash
python -m pip install -r requirements.txt
export TRADER_PRO_R120_VALIDATION_DATABASE_URL='postgresql+psycopg://...'
python ci/neon_r120_online_migration.py
unset TRADER_PRO_R120_VALIDATION_DATABASE_URL
```

Récupérer la chaîne de connexion directement dans la console Neon pour la branche de validation ci-dessus, base `trader_pro_test`, en connexion directe (pas le pooler). Ne jamais la coller dans une conversation, un commit ou un journal. La variable n'est pas stockée dans le dépôt.

## Garde-fous intégrés au runner

Le script refuse de démarrer si l'hôte n'est pas exactement l'endpoint de validation épinglé, si la base n'est pas `trader_pro_test`, si PostgreSQL n'est pas en version majeure 18, si la révision initiale n'est pas exactement `f19a6c3d8b42`, si le nombre de tables publiques diffère de 17 ou si RLS est déjà activé. Il exécute ensuite la chaîne Alembic **en mode online**, indispensable à la migration de données B2-C, puis vérifie la tête `9f120e3a2026` et FORCE RLS sur les 14 tables client attendues.

Le runner n'accepte ni l'hôte Neon production, ni un autre endpoint. Il ne fait aucun downgrade automatique. Si une migration échoue, arrêter et recréer une branche de validation isolée depuis le parent contrôlé avant toute nouvelle tentative ; ne jamais corriger en exécutant un SQL manuel qui contourne Alembic.

## Après succès

Un succès de ce runner valide uniquement la migration sur cette branche de validation. Il ne constitue pas une approbation de promotion, de déploiement, de mise en service client ou de modification de la branche Neon production.
