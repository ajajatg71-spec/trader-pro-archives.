# R214 — revue des droits fournisseurs et du périmètre des adaptateurs

Date : 15 décembre 2026  
Branche : `ci/r120-saas-readiness`  
Source logicielle examinée : artefact PG18 de R120 #506, tête `ecfe71c49a7957fbdda095cfacfc664aa685d76e`.

## 1. Conclusion opérationnelle

Ne pas activer un fournisseur dans une application SaaS client avant d’avoir obtenu les droits couvrant précisément l’usage prévu : affichage aux clients, éventuelle redistribution, données brutes ou dérivées, marchés/exchanges, pays, conservation/cache et nombre d’utilisateurs.

Les prix publics ci-dessous sont des points de repère relevés le 15 décembre 2026, pas des devis ni des autorisations juridiques. Les droits d’exchange et les accords de redistribution peuvent s’ajouter au prix de l’abonnement.

## 2. Massive

Sources officielles :
- Conditions Market Data, dernière mise à jour annoncée le 3 novembre 2026 : https://massive.com/legal/market-data-terms-of-service
- Guide officiel sur la redistribution : https://massive.com/knowledge-base/article/how-can-i-redistribute-massives-market-data
- Tarifs Business : https://massive.com/business

Constats :
- Les plans individuels sont limités à l’usage personnel, non commercial et non professionnel selon les conditions Market Data.
- Massive indique que montrer les données aux utilisateurs d’une application, publier des graphiques/tableaux ou transmettre les données à un client relève de la redistribution et exige une licence commerciale.
- La page Business affiche **Stocks Business à 2 499 USD/mois**, avec couverture US, historique, trades/quotes historiques, Fair Market Value temps réel, données de référence, corporate actions et agrégats minute. Le contrat applicable doit néanmoins préciser les droits de présentation/distribution pour le produit réel.
- Des extensions de couverture peuvent être facturées séparément : la page Business affiche notamment Full Market delayed à 499 USD/mois et Full Market temps réel à 1 999 USD/mois ; des extensions par place existent également. Ne pas assimiler le tarif de base Stocks Business à un droit NBBO consolidé illimité ou à tous les flux d’exchange.
- Les données indicatives/Fair Market Value ne doivent pas être présentées comme une cotation d’exchange exécutable.

## 3. Twelve Data

Sources officielles :
- Tarifs Business : https://twelvedata.com/pricing-business
- Règles d’usage commercial/personnel (page d’assistance mise à jour récemment) : https://support.twelvedata.com/en/articles/5332349-commercial-and-personal-usage

Constats :
- Les plans personnels sont limités à l’usage personnel/interne et n’autorisent pas l’affichage commercial aux tiers.
- Les plans Business (Venture, Enterprise, Enterprise+) autorisent l’usage commercial et l’affichage externe, sous réserve des licences de marché applicables.
- La page Business affiche **Venture à 499 USD/mois** (ou 4 990 USD/an sur la facturation annuelle affichée) et inclut l’accès à l’affichage externe. Le prix exact dépend du niveau de crédits et des options choisis.
- Twelve Data indique que la redistribution nécessite un accord distinct ; les données de régions hors États-Unis nécessitent une approbation supplémentaire pour l’usage commercial.
- Le plan Venture ne doit donc pas être traité comme une autorisation générale de retransmettre les données brutes, de les redistribuer ou de couvrir automatiquement toutes les places européennes.

## 4. EOD Historical Data (EODHD)

Sources officielles :
- Licence commerciale : https://eodhd.com/help/commercial
- Usage personnel : https://eodhd.com/help/personal-use

Constats :
- EODHD définit l’usage commercial largement : société, activité commerciale, usage pour des clients/tiers, plusieurs utilisateurs, ou affichage/distribution dans une application, un site ou un produit.
- Une licence commerciale doit être organisée avant l’ouverture à des clients ; un plan personnel n’est pas un substitut à une licence SaaS. Le fournisseur demande de préciser les datasets, APIs, audience et modalités d’affichage/téléchargement/redistribution pour établir les conditions.

## 5. Périmètre logiciel réellement intégré

Dans `app.py` :
- la chaîne commence par Alpaca (ou le simulateur lorsque `SIM` est actif) ;
- Massive est explicitement opt-in : `TRADER_MARKET_DATA_MASSIVE_ENABLED` vaut `false` par défaut, et l’adaptateur ne s’ajoute à la chaîne que si le drapeau est activé et que `MASSIVE_API_KEY` est présent ;
- Twelve Data est ajoutée uniquement si `TWELVEDATA_API_KEY` est présente dans l’environnement.

Dans la source fournisseur :
- `services/providers/massive_historical.py` implémente la lecture d’agrégats historiques journaliers et d’informations de référence/actions d’entreprise. Il ne met pas en œuvre un flux NBBO/BBO temps réel.
- `services/providers/twelvedata.py` implémente une série temporelle **journalière** (close/volume ou OHLCV). Il ne met pas en œuvre le flux WebSocket/quotes dans ce chemin.
- aucun adaptateur EODHD n’a été trouvé dans le paquet source reconstruit.

La CI utilise des clés synthétiques/stubs pour tester les contrats de code ; elle ne constitue pas une preuve d’abonnement, de couverture exchange, de licence commerciale, ni de fonctionnement authentifié auprès d’un fournisseur en production. L’artefact source ne permet pas de confirmer la valeur des secrets runtime Twelve Data ; elle doit être vérifiée dans l’environnement de déploiement sans exposer les valeurs.

## 6. Décisions et actions

1. Maintenir Massive désactivé par défaut tant que la licence et les droits des marchés/datasets utilisés ne sont pas confirmés par écrit.
2. Ne pas utiliser un plan personnel Twelve Data ou EODHD pour servir les données à des clients. Pour Twelve Data, obtenir une confirmation écrite couvrant l’affichage client et, séparément, toute redistribution brute.
3. Demander à chaque fournisseur un devis basé sur le cas réel : SaaS client enregistré/payant, pays, données historiques/journalières, prix/quotes, données dérivées, conservation/cache, exports, utilisateurs et volumes API.
4. Mettre les limites de droits dans la configuration produit : datasets autorisés, régions, délai, type d’affichage, quotas, rétention, attribution et arrêt automatique si l’abonnement/licence expire.
5. Séparer explicitement données historiques de recherche, cotations indicatives, flux temps réel et prix exécutables. Ne jamais utiliser un flux de référence/FMV comme preuve de prix exécutable.
6. Ajouter avant activation un test de conformité de configuration qui refuse un fournisseur si le produit/deployment mode dépasse les droits documentés.

## 7. Garde-fous

- Aucun abonnement ni upgrade n’a été souscrit pendant cette revue.
- Aucune clé fournisseur réelle n’a été ajoutée ou affichée.
- Aucun drapeau Massive n’a été activé et aucun flux de données fournisseur n’a été activé par ce rapport.
- Aucun ordre Paper ou Live n’a été envoyé.
- Les tarifs et droits doivent être revalidés au moment de la contractualisation ; ce document ne remplace pas le contrat fournisseur.

**Décision :** conserver Massive opt-in désactivé ; ne pas exposer de données brutes à des clients avant confirmation écrite des droits et vérification de la couverture exacte.
