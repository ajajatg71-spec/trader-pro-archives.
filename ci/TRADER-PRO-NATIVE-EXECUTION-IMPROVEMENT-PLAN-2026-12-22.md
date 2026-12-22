# Plan d'amélioration native — exécution et simulation Trader Pro 2.0

Date: 2026-12-22  
Statut: spécification d'implémentation ciblée, sans dépendance NautilusTrader.

## Base de code examinée

Les modules suivants existent déjà dans la branche de référence R236:
- `research_v1/backtesting/continuous_strategy_bridge.py`: stratégie vers ledger, validation OHLCV, horodatages timezone-aware, décision close-to-next-open, checkpoint.
- `research_v1/backtesting/continuous_portfolio_engine.py`: ledger multi-devises, FX avec âge maximal, fills rejouables, checkpoint et persistance CAS.
- `research_v1/backtesting/continuous_portfolio_repository.py`: sauvegarde transactionnelle, hash canonique, revision et contrôle de curseur.
- `services/market_data_entitlements.py`: activation des fournisseurs fail-closed selon licence.
- `services/google_cloud_kms.py`: enveloppe DEK et contexte authentifié, adaptateur non activé.
- `ci/R222-PAPER-ACCOUNTING-RECONCILIATION-2026-12-17.md`: réconciliation Paper volontairement inconclusive en l'absence de baseline d'ouverture, watermark fermé et cycle de vie complet des titres.
- `ci/R229-R234-SIX-TRACK-EXECUTION-2026-12-18.md`: état de preuve et portes de sécurité déjà documentés.

Les fonctions de coûts existent déjà dans la source de recherche. Ne pas en créer une deuxième.

## Priorité 1 — enrichir le modèle de coûts existant

Le modèle actuel prend en compte spread, impact en racine carrée de participation, commission minimale et participation maximale par barre. Améliorations natives à apporter dans le même module:
1. distinguer le prix de référence (mid, bid, ask, open) et la convention d'exécution;
2. appliquer des bornes de prix et refuser tout fill non positif ou non fini;
3. modéliser les fills partiels lorsque la taille dépasse la capacité disponible, au lieu de choisir entre fill total et rejet;
4. permettre une courbe d'impact configurable par instrument sans accepter des paramètres arbitraires non validés;
5. séparer explicitement spread, impact, slippage de latence et frais dans le résultat;
6. propager le détail des coûts au ledger sans double comptage du cash et du PnL.

La simulation doit rester conservatrice: données de volume manquantes, stale ou nulles => pas de fill simulé plutôt qu'une liquidité inventée.

## Priorité 2 — machine à états des ordres dans le code Trader Pro

Avant toute extension, réutiliser l'identifiant d'ordre client et les structures existantes. Ajouter une transition pure et testable, sans appel réseau:
- CREATED -> SUBMITTED -> ACCEPTED;
- ACCEPTED -> PARTIALLY_FILLED -> FILLED;
- SUBMITTED/ACCEPTED/PARTIALLY_FILLED -> CANCEL_PENDING;
- CANCEL_PENDING -> CANCELLED ou PARTIALLY_FILLED/FILLED si un fill tardif est confirmé;
- états terminaux REJECTED, CANCELLED, FILLED, EXPIRED.

Règles:
- un événement déjà appliqué est idempotent;
- un fill de quantité cumulée supérieure à la quantité commandée est refusé;
- un fill tardif valide après une demande d'annulation est comptabilisé, l'annulation ne l'efface pas;
- une réponse réseau inconnue ne devient ni REJECTED ni FILLED: statut UNKNOWN/PENDING_RECONCILIATION;
- toute transition conserve event_id, broker_order_id, client_order_id, execution_id, event_time et receive_time;
- les événements contradictoires sont mis en quarantaine et déclenchent réconciliation, jamais une correction silencieuse.

## Priorité 3 — réconciliation comptable sans faux statut complet

S'appuyer sur le statut inconclusive de R222/R223 et ne jamais le contourner:
- baseline d'ouverture attestée, immutable et liée à owner + trading_account;
- fenêtre de collecte avec chevauchement, curseur/watermark fournisseur et relecture dédupliquée;
- taxonomie explicite des activités cash et non-cash; type inconnu => inconclusive;
- reconstruction de positions incluant fills, transferts, splits, distributions, exercices/assignations et autres événements de titres;
- frais et cash movements rapprochés sans double comptage;
- passage à reconciled seulement quand baseline, watermark fermé, position lifecycle et rapprochement cash/fees sont tous prouvés.

## Priorité 4 — contrôles de risque pré-trade

Réutiliser le Risk Management propriétaire:
- valider identité tenant/compte, entitlement et état du compte avant toute décision;
- évaluer limites de quantité/notionnel, exposition, concentration, pertes et liquidité;
- fail-closed si profil, données de risque ou état de compte manquent;
- persister décision, version des limites, inputs et reason code;
- le worker ne peut pas désactiver ou contourner le kill switch.

## Ordre de livraison

Lot A: spécifier et implémenter la transition d'ordre pure + tests unitaires d'idempotence, fills partiels, fill tardif après cancel et résultat réseau inconnu.

Lot B: étendre le modèle de coûts existant pour les fills partiels et la liquidité conservatrice; conserver le contrat de sortie existant ou versionner explicitement.

Lot C: compléter les preuves de réconciliation R222/R223; aucun `reconciliation_complete=true` par simple snapshot.

Lot D: connecter la décision pré-trade au cycle d'ordre uniquement après validation des lots A-C.

## Garde-fous de réalisation

- Code Trader Pro natif uniquement; aucune dépendance ou code copié de NautilusTrader.
- Pas de nouvel Execution Engine parallèle.
- Pas de changement de schéma de production avant migration versionnée et revue.
- Aucun ordre Paper/Live, aucun secret, aucune migration distante, aucun déploiement.
- Ne pas rejouer les tests CI déjà verts sans changement ciblé; tests nouveaux uniquement pour les comportements ajoutés.
- Toute modification doit rester sur la branche d'intégration et faire l'objet d'une PR non fusionnée.

## État d'implémentation vérifié — 2026-12-23

Cette section distingue les contrats déjà codés des garanties qui ne sont pas encore raccordées à un stockage ou à un processus d'exploitation.

- **Cycle de vie local des ordres :** `research_v1/execution/order_lifecycle.py` fournit des transitions pures, une déduplication locale des identifiants d'événement et d'exécution, ainsi qu'une exception `LateOrderEvent` pour les événements reçus après un état terminal.
- **Quarantaine durable : NON IMPLÉMENTÉE / NON PROUVÉE.** Aucun consommateur, dépôt, table ou file existante n'a été identifié dans l'arborescence canonique de cette branche. L'exception seule ne garantit ni persistance, ni reprise, ni audit. Ne pas annoncer la quarantaine comme opérationnelle et ne pas créer un second ledger parallèle.
- **Réconciliation Paper : INCONCLUSIVE.** Le rapport R222 exige toujours une baseline d'ouverture tenant-bound, un watermark fermé des événements tardifs/corrigés et un cycle de vie complet des positions/corporate actions. Ne pas définir `reconciliation_complete=true` avant preuve des trois blocs.
- **Prochaine intégration autorisée :** identifier le contrat de persistance et le flux de réconciliation déjà présents dans la reconstruction canonique R120/R217/R222; documenter leur propriétaire, leurs clés d'idempotence, leur transaction et leur reprise; ajouter ensuite des tests d'intégration ciblés. Si aucun contrat existant ne convient, soumettre une proposition d'architecture séparée avant de créer un schéma.
- **Garde-fous inchangés :** lecture seule pour Alpaca pendant les vérifications, aucune soumission d'ordre, aucun déploiement, aucune migration Neon et aucune dépense cloud.
