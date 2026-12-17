# R222 — première passe de réconciliation comptable Paper en lecture seule

Date : 17 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Base source : artefact `trader-pro-r120-complete-source-pg18` du run R120 #554  
Base commit : `27792329410c2376e638d33a3d14e4d621eb82af`  
PR : [#1 — ouverte, brouillon, non fusionnée](https://github.com/ajajatg71-spec/trader-pro-archives./pull/1)

## Décision

R222 ajoute une première couche de contrôles comptables au flux Paper client. La synchronisation lit désormais le flux mixte des activités Alpaca, en plus des positions, ordres et fills. Elle contrôle la cohérence des valeurs de compte, des positions, des ordres et des exécutions, et conserve une preuve agrégée dans `audit_events`.

**R222 n'autorise pas encore `reconciliation_complete=true`.** Un snapshot cohérent à un instant donné ne prouve pas l'exhaustivité de l'historique financier. Tant que le solde d'ouverture, la fermeture du watermark des événements tardifs et le cycle de vie des positions ne sont pas démontrés, le résultat reste `inconclusive`.

## Changements

- Extension de l'adaptateur GET-only à `GET /v2/account/activities`, sans ajouter de route de mutation.
- Pagination par `page_token` / `page_size=100`, détection des identifiants répétés et des tokens qui ne progressent pas ; la limite de 100 pages provoque un échec fermé au lieu de renvoyer un historique tronqué.
- Lecture du compte encadrée par deux lectures de contrôle ; si les champs monétaires ou l'identité changent pendant la collecte, la preuve reste inconclusive.
- Rapprochement de la valeur de marché des positions avec `position_market_value` du courtier, puis du pont cash + valeur de marché vers equity, avec tolérance d'un centime.
- Comparaison des quantités exécutées et du prix moyen de chaque ordre avec la somme des fills.
- Comparaison des IDs FILL entre le flux global et l'endpoint FILL dédié, puis contrôle de concordance des champs ordre, symbole, sens, quantité, prix et horodatage.
- Agrégation des montants non liés aux transactions, du notionnel brut des fills et des frais observés.
- Écriture d'un événement `customer_paper_reconciliation_inconclusive` avec des agrégats et des codes de raisons uniquement ; aucun payload brut, secret, identifiant de credential ou détail d'authentification n'est ajouté.
- Extension du test PostgreSQL R221 pour prouver que le rôle de contrôle peut enregistrer ce type d'événement dans son compte scoppé, sans élargir les grants.
- Conversion des erreurs de payload de réconciliation en erreurs métier sûres du service Paper.

## Tests et CI

- Suite locale worker/runtime/synchronisation/réconciliation : **71 passed**.
- Replay du patch sur une copie propre de la source : **36 passed** pour les tests de réconciliation, de synchronisation et de credentials.
- `py_compile` et `patch --dry-run` : réussis.
- GitHub Actions R120 **#555 : 5/5 jobs SUCCESS** ; les tests R222 initiaux ont réussi sur PostgreSQL 16, 18 et 19 (**19 passed par lane**). Les tests PostgreSQL R221 du rôle de contrôle et l'insertion d'audit R222 ont également réussi dans les trois lanes. Les contrôles Holdout et namespace Linux sont verts.
- Une vérification locale supplémentaire a durci le rapprochement du payload FILL (pas seulement des IDs) et la gestion des erreurs ; cette version durcie est incluse dans le commit courant et doit être confirmée par le run CI suivant.

Le résultat #555 valide la version R222 initiale sur les environnements CI jetables. Il ne valide pas un déploiement hébergé, un compte Paper réel ou une migration Neon distante.

## Pourquoi le statut reste inconclusif

1. **Solde d'ouverture absent :** le flux d'activités expose les mouvements, mais le chemin client ne possède pas encore de solde d'ouverture attesté et immuable à partir duquel prouver le cash final.
2. **Événements tardifs :** la pagination terminée prouve qu'aucune page suivante n'est actuellement retournée ; elle ne constitue pas un watermark irrévocable empêchant une activité tardive ou corrigée d'apparaître ensuite.
3. **Cycle de vie des positions :** les fills ne suffisent pas à reconstruire les positions depuis l'origine sans classer et traiter les transferts de titres, divisions, fusions, distributions en titres, exercices/assignations et autres événements non négociés.
4. **Frais :** les frais présents dans les fills et les activités non négociées sont exposés séparément ; la classification comptable définitive et le rapprochement avec le cash historique restent à certifier.

## Porte suivante — R223

- définir un ancrage initial de cash vérifié, daté, immuable et rattaché au compte ;
- établir une fenêtre d'activité fermée avec chevauchement/relecture et déduplication pour traiter les événements tardifs ;
- classifier explicitement les types d'activités connus et refuser tout type nouveau ou non rapproché ;
- reconstruire les quantités de positions à partir des fills et des événements de titres, puis rapprocher les quantités et valeurs courantes ;
- rapprocher les frais et les mouvements de cash sans double comptage ;
- ajouter des tests PostgreSQL à deux comptes, pagination à plusieurs pages, événements retardés/dupliqués, frais, transferts et rollback ;
- ne passer à `reconciled` que si toutes les preuves sont présentes et cohérentes.

## Garde-fous

- Alpaca Paper uniquement ; endpoints GET seulement.
- Aucun ordre, annulation ou remplacement envoyé.
- Aucun credential réel déchiffré ou provisionné dans cette validation.
- Aucun KMS réel, Neon ou déploiement hébergé utilisé.
- Aucun changement de `main`, aucune fusion de PR.
- Trading Live reste verrouillé.

## Référence API

La pagination et l'endpoint d'activités utilisés sont documentés par Alpaca :
- [Retrieve Account Activities — endpoint Paper et pagination](https://docs.alpaca.markets/us/reference/getaccountactivities-2)
- [Account Activities — objets TradeActivity et NonTradeActivity](https://docs.alpaca.markets/us/docs/account-activities)

**Conclusion :** R222 apporte des contrôles comptables concrets et persistants sans prétendre clôturer une réconciliation historique que les preuves actuelles ne permettent pas encore d'affirmer. La suite logique est R223, centrée sur l'ancrage d'ouverture, les événements tardifs et le rapprochement complet du cycle de vie des positions.
