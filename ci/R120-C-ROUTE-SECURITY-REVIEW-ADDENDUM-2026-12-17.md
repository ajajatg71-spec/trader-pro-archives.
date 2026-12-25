# R120 — revue ciblée de la frontière des routes (17 décembre 2026)

## Source examinée

Artefact `trader-pro-r120-complete-source-pg16` du run GitHub Actions [#575](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50148579703), commit `c5b2ab000f39e7418a7ca0a956ac66d3606af8f1`. Archive téléchargée depuis l'artefact du run ; inventaire JSON et source reconstruite inspectés localement. Digest SHA-256 de l'archive publiée : `bd6e5ccbf27af6b80fdc6c39a1363439840543c552906110050aed1119491ffd`.

## Résultats de l'inventaire

- 373 fichiers source.
- 76 routes de production candidates.
- 17 montages de routeur détectés.
- 29 candidats de modèles SQLAlchemy.
- 555 candidats de sorties externes.
- 0 erreur d'analyse AST.

Ces nombres décrivent le périmètre détecté par l'analyse statique ; ils ne signifient ni que chaque route a été revue manuellement, ni que chaque sortie externe est vulnérable.

## Contrôles de code confirmés

1. **Routes historiques** — les routeurs historiques reçoivent la dépendance `guard`. Elle exige HTTPS, une session signée valide et, pour les méthodes autres que GET, l'en-tête anti-CSRF `x-trader: 1`. Les routes historiques restent une identité d'installation partagée : elles ne constituent pas une API SaaS multi-tenant.
2. **Hôte client isolé** — `customer_host_boundary.py` applique une liste d'autorisation stricte des chemins lorsque `TRADER_CUSTOMER_HOST_MODE=isolated` ou qu'une fonctionnalité client est activée. La liste autorise uniquement la coque client, les routes client, les ressources statiques et les contrôles de santé. Les routes legacy, dashboard, ordres, opérateur et Portfolio Lab sont bloquées. Les séquences de traversée, encodages, doubles encodages, antislashs et chemins ambigus sont refusés.
3. **Activation client** — `customer_deployment.py` exige une activation explicite, le mode hôte isolé, une origine HTTPS canonique, des DSN PostgreSQL distincts pour contrôle et runtime, le rôle non propriétaire `trader_customer_runtime`, des mots de passe distincts et des réseaux proxy de confiance précis. L'API client n'est pas montée lorsque le paramètre explicite est désactivé.
4. **Données client** — `routers/customer_api_v1.py` dérive le principal depuis la session persistée, établit le contexte RLS transactionnel depuis cet utilisateur et vérifie l'appartenance du compte avant de définir le contexte du compte de trading. Les quotas persistants IP et utilisateur échouent fermés.
5. **Opérateur** — les routes opérateur sont protégées par une identité séparée, HTTPS, Basic, TOTP, limitation persistante et protection anti-rejeu. Les lectures restent distinctes des transitions d'état, qui consomment le compteur TOTP.

## Tests rejoués sur la source de l'artefact

- Frontière hôte, montage isolé, préflight de déploiement, API client, authentification client et routeur opérateur : **74 passed**.
- Routeurs historiques auth, ordres, dashboard, analytics, historique, portefeuille, stratégie, risque et registre de recherche, plus routeur opérateur : **47 passed**.
- Total des deux groupes ciblés : **121 passed**.

Ces tests ciblés ne remplacent pas la matrice PostgreSQL #575, qui est déjà verte, ni une recette de déploiement réel.

## Risques et travaux encore ouverts

- La revue exhaustive, route par route, des 76 routes et l'analyse de toutes les 29 familles de modèles et 555 candidats de sorties externes ne sont **pas terminées**.
- Les contrôles réels du reverse proxy, de la terminaison TLS, des en-têtes transférés, de la liste d'IP proxy, du DNS/hébergement et de l'isolation réseau ne peuvent pas être prouvés par les tests unitaires ou la CI.
- Il reste à exécuter une recette d'intégration sur un hôte client dédié, avec secrets de test protégés, sans données réelles, puis à vérifier les journaux, les cookies, le CSRF, les limites de débit et le comportement de rollback.
- Les routes publiques de santé et les ressources statiques autorisées doivent rester sans données sensibles ; leur réponse réelle doit être contrôlée au déploiement.

## Décision

**Revue partielle positive, non-certifiante.** Le code examiné fournit des barrières cohérentes entre l'application historique, l'hôte client et le rôle opérateur ; les 121 tests ciblés rejoués passent. Ne pas déclarer la Phase 1 auditée ou la Phase 10 prête pour production sur cette seule base. Aucun déploiement, aucune migration Neon, aucun changement de `main`, aucun secret réel et aucun ordre broker n'ont été utilisés.
