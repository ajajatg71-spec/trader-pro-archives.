# R214 — revue des fournisseurs de données, couverture et licences

Date de vérification : **9 décembre 2026**
Objet : données historiques nécessaires à Trader Pro 2.0 (OHLCV actions, bid/ask historiques, FX, corporate actions, membres d'indices et titres radiés).
Statut : **revue documentaire pré-achat ; aucun fournisseur acheté, aucune clé ajoutée, aucune source activée**.

## 1. Conclusion

Le budget de développement de départ (50–100 € par mois) ne suffit pas à démontrer qu'une source unique fournit à la fois une couverture historique exploitable, des quotes bid/ask actions et FX, les événements d'univers/radiation, et les droits d'usage d'un SaaS exposé à des clients.

Il faut séparer trois usages qui ne sont pas interchangeables :

1. **Recherche/backtest interne** : données utilisées uniquement par l'équipe pour les tests et la R&D.
2. **Affichage client** : graphiques, prix ou données brutes visibles par les clients du SaaS ; une licence de redistribution/external display est requise.
3. **Décision/exécution** : quotes suffisamment fraîches et horodatées pour estimer spreads, prix exécutables et liquidité. Des barres OHLC ou des prix FX indicatifs ne remplacent pas des quotes bid/ask.

Ne pas activer un abonnement individuel dans un produit client par défaut. Les droits doivent être écrits dans le contrat fournisseur, par marché, endpoints, historique, utilisateurs, affichage, cache et redistribution.

## 2. Comparaison des options documentées

| Fournisseur / plan public | Prix affiché | Couverture utile | Limites / licence |
|---|---:|---|---|
| Massive Stocks Developer | 79 USD/mois | Actions US ; 10 ans de bars, trades ; minute/second aggregates | Quotes NBBO non incluses ; usage individuel |
| Massive Stocks Advanced | 199 USD/mois | Actions US ; 20+ ans ; bars, trades, quotes historiques | Mentionné « individual use / non-pros only » ; pas une licence SaaS commerciale |
| Massive Stocks Business | 2 499 USD/mois | Usage business ; 20+ ans d'historique trades et quotes, corporate actions, minute aggregates, FMV temps réel | Le prix public concerne les actions US ; autres marchés/licences à chiffrer séparément |
| Massive Currencies Starter | 49 USD/mois | 10+ ans d'historique FX ; quotes BBO historiques depuis 25-09-2009 ; 1 750+ paires | Prix public affiché dans les plans individuels ; plan Business FX non chiffré publiquement dans les pages consultées |
| Twelve Data Venture | 499 USD/mois (414 USD/mois en annualisé) | Usage externe/client-facing ; 70+ marchés ; US temps réel, Europe temps réel, Australie différée, EOD global et quotas API/WS | À confirmer endpoint par endpoint pour profondeur intraday et historique bid/ask ; le plan Basic gratuit est interne/non-display seulement |
| Tiingo Power / internal commercial | 50 USD/mois | Actions consolidées intraday 24x5 ; historique intraday actions à partir de 2019 ; Forex intraday à partir de janvier 2020 | Licences indiquées Internal Use Only ; API FX historique documentée en OHLC/last et WebSocket top-of-book en temps réel, pas une preuve de quotes FX historiques complètes |
| EODHD EOD+Intraday All-World (personnel) | 29,99 USD/mois | EOD mondial, intraday, tickers radiés, corporate actions et forex indicatif | Plan personnel ; le fournisseur précise que ses données forex/CFD sont issues de market makers/agrégations et ne sont pas appropriées comme prix exécutables |
| EODHD Commercial Internal | 399 USD/mois | Offre All-In-One en usage interne à l'entreprise | La licence interdit de montrer ou partager les données en dehors de l'entreprise ; pas adapté à l'affichage client du SaaS |
| EODHD Commercial Enterprise | 2 499 USD/mois | Offre commerciale plus étendue | Le plan Custom est à demander lorsque les clients doivent télécharger partiellement les données ; droits/exchanges exacts à confirmer par contrat |

Sources officielles consultées :
- Massive — [Stocks pricing](https://massive.com/stocks), [Business pricing](https://massive.com/business), [historical stock coverage by plan](https://massive.com/knowledge-base/article/how-much-historical-stock-data-does-massive-have), [Currencies pricing](https://massive.com/currencies), [FX historical BBO endpoint](https://massive.com/docs/rest/forex/quotes/quotes?auth=login), [FX flat-file quotes](https://massive.com/docs/flat-files/forex/quotes), [Level 2 data limits](https://massive.com/knowledge-base/article/does-massive-offer-level-2-data).
- Twelve Data — [Business pricing](https://twelvedata.com/pricing-business), [individual pricing and license separation](https://twelvedata.com/pricing), [historical prices depth](https://support.twelvedata.com/en/articles/5656039-how-to-get-historical-prices).
- Tiingo — [pricing and internal-use license](https://www.tiingo.com/about/pricing), [24x5 consolidated equities documentation](https://www.tiingo.com/documentation/equity-realtime-stock-data), [Forex API coverage and license](https://www.tiingo.com/products/forex-api).
- EODHD — [personal pricing](https://eodhd.com/pricing), [plans and features](https://eodhd.com/help/plans), [commercial pricing and usage restrictions](https://eodhd.com/commercial-pricing), [Historical Constituents API](https://eodhd.com/lp/spglobal).

## 3. Données de membres d'indices et titres radiés

EODHD expose un produit séparé de constituants historiques S&P/Dow Jones affiché à 29,99 USD/mois, avec 100+ indices actuels et 30 indices disposant de 2 à 12 ans d'historique des ajouts/exclusions. Cela peut couvrir une partie du besoin d'univers point-in-time, mais pas un univers général multi-indices complet sur toute l'histoire. Les snapshots historiques sont décrits pour 30 grands indices, dont le S&P 500 jusqu'à 12 ans.

Les plans EODHD standard annoncent des tickers radiés dans les offres EOD, mais leurs propres avertissements indiquent que les prix Forex/CFD peuvent être indicatifs et non appropriés au trading. Les métadonnées de radiation ne constituent pas un prix final de règlement, de récupération ou de liquidation. La documentation Massive signale aussi des lacunes de données FX : plusieurs majors USD présentent des semaines manquantes fin 2020, et les quotes XAUUSD/XAGUSD sont clairsemées sur certaines périodes historiques ; la couverture exacte de chaque paire doit être auditée avant backtest. Il faut donc conserver un registre distinct des règlements sourcés.

Massive fournit une référence active/inactive et `delisted_utc`, mais cela ne remplace ni les membres historiques point-in-time des indices ni les prix de radiation/settlement. Aucun des tests actuels ne prouve ces deux éléments sur un univers historique réel complet.

## 4. État de l'intégration Trader Pro actuelle

- Le client Massive `stock_bars()` et `forex_bars()` est intégré et couvert par CI.
- Le lecteur quotidien Massive est raccordé au `ProviderChain` existant, comme source secondaire facultative, avec split-adjustment et fraîcheur XNYS.
- `TRADER_MARKET_DATA_MASSIVE_ENABLED=false` par défaut. Aucune clé Massive applicative n'est configurée dans ce commit.
- Les plans individuels Massive testés ne donnent pas accès aux quotes NBBO actions ni BBO FX dans l'environnement connecté. La documentation publique montre que Stocks Advanced et Currencies Starter peuvent inclure ces endpoints pour usage individuel ; cela ne prouve pas une licence Business correspondante.
- Le test direct du plan connecté a renvoyé NOT_ENTITLED pour `/v3/quotes/SPY` et `/v3/quotes/C:EURUSD`, et pour SPY daily 2015. Les agrégats SPY et EURUSD disponibles sur des échantillons ne prouvent pas la couverture générale.
- CI #488 : [run 48220020658](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/48220020658), SUCCESS PG16/18/19, isolation synthétique et namespace Linux. Le bloc continu/ledger/bridge/Massive : 112 tests réussis par lane. Ces tests vérifient le code et les contrats, pas l'entitlement complet du fournisseur.

## 5. Recommandation opérationnelle

1. **Ne pas acheter ni activer un plan individuel** pour servir une application SaaS à des clients.
2. Pour un prototype interne sans redistribution, demander un devis écrit à Tiingo et comparer sa licence Internal Use avec le besoin réel ; vérifier spécialement quotes FX historiques, profondeur des historiques actions, corporate actions et la définition exacte de « internal ».
3. Pour un SaaS affichant des données aux clients, chiffrer les licences Business : Massive Stocks Business (prix public 2 499 USD/mois) et le volet Currencies Business, dont le prix n'est pas publiquement confirmé ici ; ou Twelve Data Venture (prix public 499 USD/mois) en demandant confirmation écrite de la couverture/historique exact des actions et FX requises.
4. Évaluer EODHD comme source d'univers historique et d'EOD/intraday de recherche distincte, mais ne pas utiliser ses prix indicatifs FX/CFD comme quotes exécutables. Vérifier la licence de l'add-on S&P Global Constituents pour une utilisation commerciale.
5. Avant toute intégration de production, demander par écrit : droit de cache, affichage externe, redistribution, calcul de signaux dérivés, nombre d'utilisateurs, historique inclus, endpoints exacts (NBBO/BBO), fréquence et droits d'archivage.

**Décision en attente :** le choix du fournisseur commercial et du niveau de licence doit être validé avant de modifier les secrets, d'activer la source Massive ou de remplacer la source primaire Alpaca.

## 6. Garde-fous

- Aucun abonnement n'a été acheté et aucun upgrade n'a été effectué.
- Aucun secret, token ou mot de passe n'a été copié dans GitHub ou dans cette note.
- Aucun fournisseur n'est activé par ce rapport ; Massive reste désactivé par défaut.
- Aucune migration Neon, aucun ordre Paper/Live et aucun changement sur `main`.
