# R223 / contrôle simultané des quatre chantiers — 17 décembre 2026

## Synthèse

Cette passe avance simultanément les contrôles Alpaca Paper, Neon, PostHog et la CI. Elle ne constitue pas une déclaration de mise en production : la réconciliation comptable complète et la migration Neon en ligne restent bloquées par des preuves ou conditions externes non disponibles.

## 1. Alpaca Paper — correction R223

- Le connecteur Alpaca Paper répond en lecture seule.
- Compte consulté : actif, USD, trésorerie et valeur de portefeuille à 100 000 USD ; zéro position, zéro ordre ; l'historique retourné montre le crédit initial JNLC de 100 000 USD.
- Le flux d'activités a été paginé jusqu'à réponse vide. Cela ne certifie pas l'absence d'événements tardifs.
- Le patch R223 introduit une liste blanche des types explicitement monétaires. Les types de transfert de titres, opérations sur titres, splits, fusions et opérations sur options sont classés comme cycle de vie des positions non réconcilié ; les types inconnus ne sont plus additionnés à la trésorerie.
- Le pont de trésorerie soustrait maintenant les frais de fills exactement une fois, en plus des flux d'exécution et mouvements monétaires.
- Compteurs agrégés ajoutés : activités de cycle de vie des positions et activités non prises en charge. Aucun payload brut ou identifiant broker n'est exposé par le résultat de réconciliation.
- Tests ciblés sur source reconstruite : **87 passed** pour les huit modules Paper ; rejeu du patch R223 sur une source propre R222 : **52 passed** pour réconciliation, sync et credentials.
- reconciliation_complete reste volontairement false dans le flux normal tant que le solde d'ouverture certifié, le watermark d'événements tardifs et la reconstruction des positions/corporate actions ne sont pas prouvés.

Aucun ordre Paper ou Live n'a été soumis. Le compte du connecteur ne doit pas être assimilé à un compte client multi-tenant sans rattachement explicite.

## 2. Neon — cible correcte retrouvée, migration en ligne bloquée

Le runbook R120 épingle le projet de validation trader-pro-ci-validation-2026-11-26, ID long-butterfly-24636550, branche trader-pro-r120-saas-validation, ID br-long-darkness-bh7m4yby, base trader_pro_test, rôle trader_pro_ci, endpoint direct ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech.

Recontrôle Neon API :
- branche de validation et branche parent ci-validation désormais en état archived ;
- plan Free v3 au-dessus du quota d'activité : 4 172 s utilisés pour 3 600 s autorisées sur la période du 1 au 31 décembre 2026 ;
- liste de base accessible, mais l'inspection SQL/table sur la branche a répondu HTTP 402 quota exceeded ;
- aucun SQL de modification ni migration Alembic n'a été exécuté.

La base Trader pro (noisy-salad-33266632) est un autre projet ; sa base trader_pro_test contient 17 tables mais reste à Alembic f19a6c3d8b42, et son system_safety_state est RECONCILING. Elle n'est pas la cible épinglée du runbook R120. Ne pas la substituer à la branche de validation et ne pas modifier production.

La validation distante requiert que la branche ciblée soit réactivée et que le quota soit de nouveau disponible (ou que le propriétaire change explicitement le plan), puis une DSN Direct correcte dans le secret GitHub TRADER_PRO_R120_VALIDATION_DATABASE_URL. Le runner existant conserve ses contrôles exacts d'hôte, base, rôle, PostgreSQL 18, révision initiale et RLS. Aucun assouplissement ni contournement du runner n'est proposé.

## 3. PostHog — cible unique détectée, installation SDK bloquée

- projects-get retourne un seul projet dans le compte connecté : Default project, ID 380324, ingestion EU (https://eu.i.posthog.com).
- Ce projet n'a encore ingéré aucun événement et son onboarding snippet n'est pas terminé.
- Aucun SDK PostHog n'est présent dans la source reconstruite : ni posthog-js dans le frontend React/Vite, ni paquet Python posthog côté FastAPI.
- La tentative d'installation npm s'est terminée par une erreur DNS vers le registre npm ; le paquet Python n'est pas disponible dans l'environnement local non plus.
- Aucun token n'a été écrit dans le dépôt, aucun événement n'a été envoyé et aucun enregistrement de session n'a été activé.

Le projet PostHog détecté est le seul candidat dans le compte connecté, mais son nom est générique. Avant de configurer son token dans l'environnement du service, le propriétaire doit confirmer que Default project est bien le projet Analytics de Trader Pro. L'installation des SDK React et FastAPI devra ensuite être exécutée depuis un environnement avec accès au registre des paquets, sans rendre les variables obligatoires au démarrage.

## 4. CI — isolation holdout validée sur canari synthétique

- R120 #557, tentative 2 : SUCCESS.
- PostgreSQL 16, 18 et 19 : succès sur la chaîne Alembic, R219 RLS/fencing/concurrence, R221 isolation du rôle Paper, backup/restore, R210 et R211.
- linux-mount-namespace-isolation : succès.
- Le job holdout-isolation, qui avait échoué sur Docker exit 125 pendant l'initialisation du volume au premier passage, a été relancé seul : tentative 2 SUCCESS.
- La preuve est un canari Docker synthétique éphémère. Elle ne constitue pas une attestation du vrai volume holdout ou de l'hôte de production.

Run : https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/50107765440

## CI R223

Le patch ci/patches/r223-paper-activity-taxonomy.patch et son étape de test sont ajoutés après R222 dans le workflow R120. Le run déclenché par le commit workflow doit être vérifié avant de déclarer R223 vert en CI.

## Garde-fous

- Branche ci/r120-saas-readiness, PR #1 toujours ouverte et brouillon.
- Ne pas merger ni modifier main.
- Ne pas migrer Neon production.
- Ne pas activer les ordres Paper/Live.
- Ne pas marquer le ledger client reconciled tant que les trois preuves d'ouverture, watermark et cycle de vie des positions manquent.