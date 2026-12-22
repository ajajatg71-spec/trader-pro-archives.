# Note d'amélioration ciblée inspirée de NautilusTrader — Trader Pro 2.0

Date: 2026-12-22  
Statut: proposition d'améliorations internes; aucun portage de moteur tiers  
Portée: améliorer les composants Trader Pro existants sans remplacer leur architecture.

## Décision ferme

Trader Pro 2.0 reste un produit et un codebase indépendants. NautilusTrader est uniquement une
référence d'ingénierie pour identifier des pratiques utiles. Nous ne copions pas son architecture
complète, ne remplaçons pas nos services par son moteur et ne créons pas un deuxième moteur de
trading parallèle.

Aucun code NautilusTrader n'est importé ou copié par cette proposition. Toute implémentation
doit être écrite dans les modules Trader Pro existants, selon leurs contrats et leurs conventions.

## Améliorations ciblées à examiner dans notre code

### 1. Cycle de vie des ordres et machine à états

Renforcer notre Execution Engine existant avec une machine à états explicite et déterministe:
- transitions autorisées entre submitted, accepted, partially_filled, filled, cancel_pending,
  cancelled, rejected et expired;
- événements dupliqués ou tardifs idempotents;
- identifiants client, broker et exécution conservés séparément;
- commandes dont le résultat réseau est inconnu traitées comme incertaines, jamais comme rejetées
  ou exécutées par supposition;
- journal append-only et réconciliation à partir des événements broker.

Ne pas ajouter une seconde implémentation d'Execution Engine.

### 2. Modèle événementiel et contrats de données

Améliorer les contrats internes existants:
- événements typés, horodatage UTC et ordre causal explicite;
- distinction entre event time, receive time et processing time;
- validation stricte des séquences, doublons, trous et événements hors ordre;
- schémas versionnés et compatibilité explicite;
- rejeu déterministe à partir d'un journal immuable.

### 3. Fidélité du backtesting

Renforcer notre moteur de backtesting actuel, sans le remplacer:
- séparation stricte signal/decision time et fill time;
- modèle explicite de spread, frais, slippage, latence, liquidité et partial fills;
- règles de remplissage spécifiques à l'instrument et à la place;
- prévention du look-ahead et des biais survivorship;
- prise en compte des corporate actions, FX, calendriers et changements d'univers;
- même contrat de décision de stratégie entre simulation et Paper lorsque cela est sûr.

Les résultats doivent rester compatibles avec le ledger et les formats de résultats Trader Pro.

### 4. Pré-trade risk et contrôles d'exécution

Renforcer notre Risk Management propriétaire:
- validation obligatoire avant toute commande;
- limites par tenant, compte, stratégie, instrument et portefeuille;
- limites de quantité/notionnel, exposition, concentration et pertes;
- kill switch fail-closed et refus par défaut si le profil de risque ou l'état du compte est indisponible;
- preuve persistée de la décision de risque et de la version des limites appliquées.

Le Risk Engine tiers ne remplace jamais notre politique de risque.

### 5. Portfolio et réconciliation

Améliorer la cohérence entre ordres, fills, cash et positions:
- grand livre des événements financiers idempotent;
- rapprochement broker vs ledger local;
- traitement des exécutions partielles, frais, dividendes, splits et corrections;
- checkpoints reprenables avec contrôle de révision/CAS;
- aucun PnL ou solde reconstruit à partir d'informations manquantes ou supposées.

Conserver le ledger continu et les frontières PostgreSQL déjà développés.

### 6. Observabilité et reproductibilité

Ajouter aux résultats de simulation et d'exécution:
- identifiants de corrélation et de causalité;
- versions des stratégies, données, paramètres et modèles de coûts;
- checksums des datasets et artefacts;
- métriques de latence par étape, retards de flux, rejets et écarts de réconciliation;
- capacité à reproduire une simulation sans accès réseau ni secrets.

## Ordre de priorité recommandé

1. Ordres: machine à états, idempotence, événements tardifs et résultat réseau incertain.
2. Backtesting: coûts, liquidité, partial fills et causalité.
3. Réconciliation: cohérence cash/positions/frais et rejeu.
4. Risk: contrôles pré-trade cohérents et fail-closed.
5. Observabilité: traçabilité et reproductibilité.

Avant chaque changement, réutiliser les modules et preuves déjà présents dans Trader Pro. Ne pas rejouer une fonction déjà validée sans défaut concret identifié.

## Contraintes non négociables

- Pas de copie du dépôt NautilusTrader, de son moteur ou de ses adaptateurs.
- Pas de dépendance NautilusTrader ajoutée au runtime Trader Pro.
- Pas de deuxième moteur en parallèle.
- Pas de changement de Python 3.12 pour le produit existant.
- Pas de modification de PostgreSQL, RLS, tenants, workers, holdout ou KMS sans nécessité démontrée.
- Aucun déploiement, migration, ouverture réseau, dépense cloud ou changement de production.
- Aucun ordre Paper ou live; le trading réel reste désactivé.
- Ne pas fusionner cette PR sans revue et décision explicites.

## Référence

NautilusTrader sert uniquement de source d'inspiration pour les modèles événementiels, le cycle
de vie des ordres, la simulation et les contrôles d'exécution:
https://github.com/nautechsystems/nautilus_trader

Les implémentations restent natives à Trader Pro 2.0.
