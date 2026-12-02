# Trader Pro 2.0 — R199 : liquidité, risque continu et holdout
Date : 2 décembre 2026

## Portée et preuve

R199 complète les modules de recherche R196/R197 sans activer de broker et sans créer d'ordres. Les modifications restent sur `ci/r120-saas-readiness`; `main` n'est pas modifiée.

Validation locale sur la source R280 reconstruite, avec les ajouts R199 appliqués :
- **40 tests ciblés réussis** (coûts/exécution, registre expérimental, replay OOS continu, walk-forward et backtest portefeuille).
- Compilation Python des modules R199 réussie.
- Cette passe est une validation locale ; elle ne remplace pas une CI GitHub sur le dernier SHA ni un test sur historique réel ou un compte Paper.

Dernière preuve GitHub disponible au moment de ce rapport :
- R120 #370 : PostgreSQL 16 et 19 terminés avec succès. PG19 reste une matrice expérimentale.
- PostgreSQL 18 a validé toutes les étapes jusqu'au smoke Neon facultatif ; celui-ci a correctement refusé sa DSN car les champs TLS, hôte, base et identifiants ne correspondent pas au ciblage strict. Aucune migration Neon n'a été tentée.
- R120 #371 a été annulé pendant une mise à jour successive de la branche. Il ne valide pas les derniers ajouts R199.
- Le workflow a été ajusté pour que l'échec du smoke Neon reste visible mais ne saute plus les validations locales/PG indépendantes en aval. Il faut une exécution GitHub sur le HEAD R199 pour confirmer ce comportement.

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
