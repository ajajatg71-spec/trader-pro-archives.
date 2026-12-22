# ADR — Intégration isolée de NautilusTrader dans Trader Pro 2.0

Date: 2026-12-22  
Statut: proposé, branche d'intégration isolée  
Portée: backtesting/recherche d'abord; aucun ordre broker, aucun déploiement.

## Décision

Évaluer NautilusTrader comme moteur spécialisé de simulation événementielle et, ultérieurement,
comme moteur d'exécution derrière les frontières de sécurité existantes de Trader Pro 2.0.
Ne pas remplacer le SaaS, PostgreSQL, les tenants/RLS, les workers, le ledger financier,
le Risk Management propriétaire, ni les adaptateurs de broker existants.

L'intégration doit être **hors processus** au premier stade. Le service Trader Pro actuel reste
sur Python 3.12. Le runtime Nautilus est isolé dans un environnement séparé compatible avec
la version Nautilus choisie. La communication se fait par un contrat versionné (JSON/JSONL
ou HTTP local authentifié), jamais par import direct du runtime Nautilus dans l'API Python 3.12.

## Pourquoi cette frontière

- La branche de développement de Nautilus documente actuellement Python 3.13–3.15 et Rust
  1.100.1; elle n'est donc pas une dépendance directe sûre pour le runtime Python 3.12 actuel.
- Le cœur Rust et le modèle événementiel de Nautilus peuvent apporter une simulation plus
  fidèle, un moteur multi-instruments et des composants data/execution réutilisables.
- Nautilus ne fournit pas à lui seul le SaaS multi-tenant, les permissions clients, la RLS,
  la facturation, les politiques de risque propres à Trader Pro, ni notre réconciliation métier.
- L'isolation de processus réduit le couplage des versions, facilite le rollback et permet de
  désactiver le moteur sans affecter l'API principale.

## Périmètre d'adoption par phase

### Phase A — Backtesting isolé (seul périmètre autorisé initialement)

1. Exporter un jeu de données immuable et identifié par checksum depuis les services Trader Pro.
2. Transmettre au worker Nautilus un manifeste contenant schema_version, dataset_id,
   checksum, instruments, devise, timezone, plage temporelle, fréquence et hypothèses de coûts.
3. Exécuter uniquement des backtests historiques déterministes, sans client d'exécution live.
4. Retourner un artefact de résultats signé/logiquement lié au manifeste: ordres simulés,
   fills simulés, positions, equity curve, frais, slippage, métriques et erreurs.
5. Importer les résultats dans Trader Pro comme résultats de recherche non exécutables.
6. Comparer les résultats avec le moteur historique Trader Pro sur des jeux de référence.

### Phase B — Recherche et validation

Comparer, sur les mêmes données:
- causalité des signaux et absence de look-ahead;
- règles de remplissage, latence, partial fills et ordre des événements;
- frais, spread, slippage, liquidité et contraintes d'instruments;
- corporate actions, FX, calendriers et changements d'univers;
- drawdown, CVaR, exposition, turnover et stabilité hors échantillon;
- reproductibilité à partir du même manifeste et de la même version moteur.

Les écarts sont documentés et expliqués; aucune métrique ne doit être fusionnée silencieusement.

### Phase C — Exécution Paper (interdite tant que les portes ne sont pas vertes)

Seulement après validation distincte: connecter un adaptateur Paper isolé. Tout ordre doit
passer par les contrôles Trader Pro: identité tenant/compte, entitlement, kill switch,
limites pré-trade, idempotency key, journal durable et réconciliation broker. Le runtime
Nautilus ne reçoit jamais de credential multi-tenant global et ne peut pas contourner ces
contrôles.

Le mode live et le capital réel restent hors périmètre de cette ADR.

## Contrat d'intégration proposé

Requête de job:
- contract_version: version sémantique obligatoire;
- job_id: UUID idempotent;
- mode: `backtest` uniquement en phase A;
- dataset: identifiant immuable, checksum SHA-256 et URI interne;
- engine: version Nautilus exacte, version adaptateur, configuration;
- strategy: identifiant/version et paramètres validés;
- risk_profile: copie figée des contraintes de simulation;
- execution_model: modèle de frais, slippage, spread, latence et liquidité.

Réponse:
- job_id et contract_version;
- status: succeeded / failed / cancelled;
- engine_version et adapter_version;
- input_checksum et result_checksum;
- timestamps UTC;
- métriques, courbes, fills simulés et références aux artefacts;
- erreurs structurées, sans secrets ni données de credentials.

Le worker refuse par défaut les champs inconnus, les versions de contrat non supportées,
les datasets dont le checksum ne correspond pas, les stratégies non autorisées et tout mode
autre que backtest en phase A.

## Contrôles de sécurité obligatoires

- Aucun secret broker, token API ou credential client dans le manifeste ou les logs.
- Pas de réseau sortant depuis le worker de backtest; données préchargées et figées.
- Pas d'accès à PostgreSQL de production; résultats transmis via l'API interne contrôlée.
- Worker non privilégié, filesystem éphémère, limites CPU/mémoire/temps.
- Aucun volume Holdout monté dans le worker; le holdout final reste isolé et inaccessible.
- Le dataset de validation et le holdout final sont distincts; aucune sélection de modèle sur le holdout.
- Kill switch global fail-closed; phase A n'a aucun chemin d'ordre.
- Journalisation des versions, checksums et paramètres pour reproduire chaque run.

## Compatibilité et licence

Ne pas installer `develop` ou une pré-release sans décision explicite. Choisir une release
stable compatible avec l'environnement isolé, figer le commit/version et les dépendances,
puis examiner les notes de migration. La branche `develop` annonce Python 3.13–3.15;
le runtime Trader Pro est Python 3.12.

Le dépôt NautilusTrader est sous LGPL-3.0. Avant toute distribution commerciale, faire valider
les obligations applicables à la liaison, aux modifications, aux notices et à la fourniture
du code source correspondant. Cette ADR ne constitue pas un avis juridique.

## Critères d'acceptation avant activation

- Le worker de backtest ne possède aucune capacité d'exécution broker.
- Contrat versionné et validation stricte des entrées/sorties.
- Reproductibilité exacte des checksums et des configurations.
- Comparaison documentée avec le moteur Trader Pro existant sur datasets de référence.
- Aucun accès au holdout final et aucun accès aux secrets.
- Coût nul dans le périmètre initial: exécution locale/CI déjà disponible, aucune ressource cloud payante.
- Rollback simple par désactivation du worker; aucun changement au schéma de production.

## Hors périmètre explicite

Aucun déploiement, migration DB, activation KMS, connexion live, ordre Paper/réel,
modification du kill switch, changement de broker, ouverture réseau ou dépense cloud.

## Références techniques

- https://github.com/nautechsystems/nautilus_trader
- https://nautilustrader.io/docs/
- https://github.com/nautechsystems/nautilus_trader/blob/develop/LICENSE
- Trader Pro: `research_v1/backtesting/continuous_strategy_bridge.py`,
  `research_v1/backtesting/continuous_portfolio_engine.py`,
  `services/market_data_entitlements.py`, `services/google_cloud_kms.py`.
