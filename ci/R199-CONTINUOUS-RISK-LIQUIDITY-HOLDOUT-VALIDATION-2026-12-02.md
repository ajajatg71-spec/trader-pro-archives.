# Trader Pro 2.0 — R199 : liquidité, risque continu et holdout
Date : 2 décembre 2026

## Portée et preuve

R199 complète les modules de recherche R196/R197 sans activer de broker et sans créer d'ordres. Les modifications restent sur `ci/r120-saas-readiness`; `main` n'est pas modifiée.

Validation locale sur la source R280 reconstruite, avec les ajouts R199 appliqués :
- **40 tests ciblés réussis** (coûts/exécution, registre expérimental, replay OOS continu, walk-forward et backtest portefeuille).
- Compilation Python des modules R199 réussie.
- Cette passe est une validation locale ; elle ne remplace pas une CI GitHub sur le dernier SHA ni un test sur historique réel ou un compte Paper.

Dernière preuve GitHub :
- [R120 #379](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46923477802) : **SUCCESS**, trois jobs terminés avec succès sur PostgreSQL 16, 18 et 19 (PG19 reste une matrice expérimentale).
- Le bloc R199 a passé **40 tests par version** ; le bloc continu OOS et son walk-forward/backtest a passé 30 tests par version. La redaction d'exception et les validations de schéma/packaging ont également passé.
- La chaîne Alembic complète, backup/restore et inventaire statique ont terminé sur PG16/18/19 ; l'inventaire indique 324 fichiers source, 74 routes candidates, 17 montages de route, 27 candidats modèles SQLAlchemy, 428 candidats de sorties externes et zéro erreur d'analyse AST. Ce comptage est un inventaire statique, pas un audit manuel.
- Réserve Neon : la lane PG18 a exécuté le smoke facultatif, mais le runner a refusé la DSN avec le diagnostic `pinned Neon DSN preflight mismatch (sslmode, host, database, username_present, password_present)`. Le workflow a `continue-on-error` sur ce smoke facultatif afin que les validations PostgreSQL indépendantes continuent. **Aucune migration Neon n'a été tentée ; le smoke en ligne n'est pas validé.**
- SHA validé : `41a6026a66efb32ffd96e8a3607a77791f646f5f`. PR #1 reste ouverte en brouillon/non fusionnée ; `main` conserve sa base SHA `22e4c7ffc43fb0dd5d3277a4822fa17f710774f6`.

## 1. Coûts d'exécution et liquidité

Le modèle de recherche estime :
- demi-spread à partir d'une hypothèse configurée en basis points ;
- impact de marché via une approximation racine carrée de la participation au volume de la barre ;
- commission proportionnelle avec minimum configurable ;
- limite stricte de participation au volume de la barre, avec refus de la simulation si la limite est dépassée.

Chaque fill rapporte prix, commission, coût de spread, coût d'impact et taux de participation. Les tests couvrent les achats et ventes défavorables, le minimum de commission, le plafond de participation et le rejet d'entrées invalides.

Limites : le spread est une hypothèse fixe, pas un spread bid/ask observé ; le volume est celui de la barre, pas une courbe intraday ni une profondeur de carnet ; l'impact racine carrée est un proxy, pas une calibration empirique. Pas de partial fills, position dans la file, FX, borrow, funding, commissions propres à un broker, ni simulation de liquidité intrabar. Aucun de ces résultats ne constitue une estimation de coût garanti.

## 2. Portefeuille continu, drawdown et CVaR

Le replay OOS conserve un seul état portefeuille sur des fenêtres contiguës et non chevauchantes : trésorerie, positions, intentions en attente, frais et fills traversent les frontières de folds. Le test vérifie la continuité et la conservation des paramètres choisis par les folds.

R199 ajoute :
- les épisodes de drawdown : début, pic précédent, creux, récupération éventuelle, profondeur et durée ;
- le maximum drawdown et la durée maximale/moyenne sous l'eau ;
- une mesure P95 de profondeur underwater ;
- VaR historique et CVaR historique 95 % sur les rendements journaliers du portefeuille ;
- des intervalles bootstrap par blocs pour rendement terminal, rendement moyen, maximum drawdown et CVaR95.

Les entrées non finies, booléennes, les valeurs d'equity non positives et les rendements ≤ -100 % sont refusés. Les rapports restent en mode diagnostic ; moins de 20 rendements donne un statut d'observations insuffisantes pour les métriques de queue.

Limites : VaR/CVaR sont historiques et dépendent de l'échantillon ; le bootstrap est conditionnel à la stratégie, aux données et aux hypothèses de coûts. Il ne corrige pas à lui seul le data snooping, le survivorship bias, les régimes absents ou les erreurs de provenance. Il ne prouve ni rendement futur, ni robustesse Paper.

## 3. Registre d'expériences et holdout

Le registre SQLite :
- conserve les essais de développement dans un journal append-only ;
- stocke le hash des paramètres et le fingerprint de l'ensemble de données ;
- gèle une famille après sa revendication du holdout final ;
- refuse qu'un fingerprint de développement soit revendiqué comme holdout, même entre familles ;
- rend un fingerprint de holdout unique entre toutes les familles et interdit de le réutiliser dans un essai ultérieur ;
- enregistre un résultat immuable avec hash et sans activation automatique.

Les tests vérifient les réutilisations inter-familles, la réservation du fingerprint après claim, le journal append-only et le résultat unique.

**Limite essentielle :** le registre est un journal d'audit, pas une barrière d'accès aux données. Le fingerprint fourni par l'appelant n'atteste pas l'origine du fichier et le code ne retire pas physiquement l'accès aux données holdout. Le véritable holdout final reste à isoler dans un emplacement/jeu de données séparé, avec contrôle d'accès, empreinte calculée sur les octets source, versionnement immuable et un seul évaluateur final. Il ne doit pas être consulté pour choisir ou retoucher les stratégies.

## Garde-fous

- Pas de connexion broker, pas d'ordre Paper/Live, aucun capital autorisé.
- Pas de migration ou écriture Neon ; la DSN invalide n'a pas été contournée.
- Pas de modification de `main`, PR #1 non fusionnée.
- Aucune conclusion de rentabilité ou de performance future n'est tirée de données synthétiques ou de ces tests.


## 4. R200 — coffre de holdout scellé

Un module séparé `research_v1.validation.sealed_holdout.SealedHoldoutVault` complète le registre :
- empreinte SHA-256 calculée sur les octets du dataset, et non fournie comme chaîne libre ;
- stockage de l'objet sous un nom dérivé de cette empreinte dans un répertoire distinct, répertoire `0700` et objet `0400` ;
- retrait du fichier de staging après réservation du holdout ; si ce retrait ne peut pas être confirmé, l'évaluation reste bloquée ;
- nouvelle vérification que le fichier de staging n'a pas réapparu avant l'évaluation ;
- revendication et tentative d'évaluation uniques par famille et fingerprint ; une tentative échouée est consommée et ne peut pas être rejouée ;
- vérification de l'empreinte et de la taille avant d'appeler l'évaluateur ;
- sortie limitée à une liste autorisée de métriques numériques ; les résultats et les tentatives sont append-only et hashés.

### Preuve R200
- CI [#386](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46925347081) : **SUCCESS**, SHA `8c69de243adeae2f2c01cef0c5a66b5d18842e49`.
- Trois jobs réussis : PostgreSQL 16, 18 et 19 (19 reste un canary expérimental).
- **45 tests ciblés réussis par version**, incluant coûts/liquidité, portefeuille OOS continu, drawdown/CVaR, registre inter-familles, scellement exact des octets, retrait du staging, intégrité, évaluation unique et refus si le staging réapparaît.
- Alembic, backup/restore, inventaire statique et packaging ont terminé avec succès dans les trois jobs.
- Inventaire PG18 : 326 fichiers source, 74 routes candidates, 17 montages de route, 27 candidats modèles SQLAlchemy, 431 candidats de sorties externes, zéro erreur AST. Cet inventaire est statique, pas une revue manuelle exhaustive.

### Limite d'isolation non négociable
Le coffre garantit le flux de scellement et les règles de lecture/évaluation dans le code. Les bits POSIX `0700/0400` ne protègent pas contre un processus privilégié utilisant le même compte système. Avant de déposer un véritable jeu holdout, l'environnement doit monter le répertoire du coffre sur un volume séparé, avec identité système dédiée, accès lecture seule réservé à l'évaluateur et sans montage dans les workers de recherche. **Aucun dataset historique réel n'a encore été scellé** : les tests utilisent des fichiers temporaires synthétiques. Le holdout de production reste donc à mettre en place sur ce stockage séparé.

### Réserve Neon
Dans le job PG18 du run #386, le smoke Neon facultatif a encore refusé la DSN avec `pinned Neon DSN preflight mismatch (sslmode, host, database, username_present, password_present)`. Le contrôle est toléré pour ne pas bloquer les validations locales indépendantes ; aucune migration ou écriture Neon n'a été tentée. Le succès global CI ne signifie pas que Neon est connecté ou migré.


## 5. R201 — correction des comparaisons multiples

Le registre d'expériences stocke désormais `validation_p_value` avec chaque essai lorsqu'une p-value de validation pré-spécifiée est fournie. Cette p-value fait partie de l'empreinte immuable de l'essai. Le code ne fabrique pas de p-values : leur calcul statistique et leur validité restent sous la responsabilité du protocole qui enregistre l'essai.

Le rapport de famille calcule et expose :
- les p-values ajustées **Holm** (contrôle du risque familial) ;
- les q-values **Benjamini–Hochberg** (contrôle FDR, avec ses hypothèses de dépendance) ;
- les indicateurs de seuil à 5 %, sans activer automatiquement une stratégie ;
- le nombre total d'essais de la famille, le nombre de p-values enregistrées et le nombre d'essais sans p-value.

Le dénominateur des corrections inclut **tous les essais enregistrés** dans la famille. Les essais sans p-value sont conservativement considérés comme non significatifs (`p=1`) pour le dénominateur, afin de ne pas réduire artificiellement le nombre de comparaisons. Les p-values doivent provenir de tests pré-spécifiés valides ; les essais manuels ou non enregistrés restent une source de biais. L'extension SQLite ajoute la colonne `validation_p_value` aux bases existantes sans réécrire leurs anciens enregistrements ni leurs hashes.

### Preuve R201
- CI [#388](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46926487418) : **SUCCESS**, première intégration des corrections Holm/BH.
- CI [#390](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46927031117) : **SUCCESS**, commit `f7e93d8d83495e8ee8a762a0dd57fcfee88a9efb`.
- Trois jobs terminés avec succès : PostgreSQL 16, 18 et 19 (19 reste un canary expérimental).
- **49 tests ciblés réussis par version**, incluant les coûts/liquidité, le replay OOS, le drawdown/CVaR, le coffre sealed holdout, l'append-only, les migrations de schéma, les valeurs de référence Holm/BH et le dénominateur couvrant les essais sans p-value.
- Contrôle croisé local : les exemples de référence Holm/BH concordent avec `statsmodels`. Ce contrôle indépendant complète les tests, sans remplacer la validation des hypothèses des p-values.

### Limites statistiques
Les corrections ne corrigent pas des p-values mal spécifiées, des données biaisées, le survivorship bias, des essais non consignés ou une stratégie choisie après consultation répétée du holdout. Holm fournit un contrôle familial robuste à la dépendance sous ses conditions usuelles ; Benjamini–Hochberg suppose l'indépendance ou une dépendance positive appropriée. Les rapports restent des diagnostics de recherche, pas une preuve de performance future.

### Réserve Neon — run #390
Le smoke Neon facultatif de la lane PG18 affiche encore dans les logs le refus du runner strict : `pinned Neon DSN preflight mismatch (sslmode, host, database, username_present, password_present)`. Le job global reste vert parce que ce contrôle externe est facultatif et toléré ; **aucune migration Neon n'a été tentée**. Le résultat CI valide la matrice locale PostgreSQL, pas la connexion en ligne Neon.
