# R120-E2 — santé de l'outbox et runbooks d'exploitation

Date : 30 novembre 2026  
Statut : **validé dans le workflow R120 #133 — 136 tests réussis, 1 avertissement non bloquant, 0 échec**.

## Mesures ajoutées

`customer_email_outbox_health.py` fournit `get_customer_email_outbox_health(db)`, une fonction interne sans route HTTP. Elle expose uniquement :
- nombre de messages pending / in_progress / sent / dead_letter ;
- nombre de messages pending immédiatement éligibles (`available_at <= now`) ;
- âge du plus ancien message pending éligible ;
- nombre de baux worker expirés ;
- codes d'alerte agrégés : `pending_backlog_sla_breached`, `expired_worker_lease`, `dead_letter_present`.

Aucun user_id, email, id de message, contenu, jeton, erreur fournisseur ou secret n'est renvoyé. Le SLA de backlog est paramétrable dans une plage bornée. Les messages en retry dont `available_at` est dans le futur sont comptés dans pending, mais exclus du calcul du retard jusqu'à leur échéance. Le worker journalise maintenant les compteurs dans le message et dans les champs structurés du LogRecord, sans donnée client. La livraison reste at-least-once ; le fournisseur réel doit appliquer l'idempotence.

## Seuils initiaux proposés (à calibrer)

| Signal | Seuil de départ | Réponse |
|---|---:|---|
| `/ready` PostgreSQL | 3 échecs consécutifs | alerte critique, retirer l'instance du trafic |
| pending backlog | plus de 300 s | vérifier worker, provider et disponibilité DB |
| lease expiré | supérieur à 0 de façon persistante | vérifier crash/arrêt du worker et fencing |
| dead-letter | supérieur à 0 | inspection via outil opérateur restreint, sans afficher le payload |
| provider error | taux d'échec soutenu | pause livraison, vérifier quota/provider, conserver l'idempotence |

Ces seuils sont des valeurs initiales de runbook, pas des alertes actuellement déployées. La CI [R120 #133](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46496806690) exécute les 3 tests E2 et passe à 136 tests au total ; PostgreSQL 16 valide en parallèle les migrations et la frontière RLS.

## Runbooks

### 1. PostgreSQL non prêt

1. Vérifier `/ready` et les logs d'erreur expurgés.
2. Contrôler la connectivité et l'état du cluster dans l'environnement hébergé.
3. Vérifier le head Alembic et les grants du rôle runtime ; ne pas lancer de migration corrective à l'aveugle.
4. Retirer le trafic de l'instance ; restaurer depuis le point de sauvegarde validé si corruption confirmée.
5. Ne pas basculer silencieusement vers SQLite ou JSON.

### 2. File email en retard / baux expirés

1. Vérifier qu'un worker autorisé est actif et qu'il utilise le bon keyring.
2. Contrôler le pool PostgreSQL, les baux et l'horloge UTC.
3. Ne pas supprimer ni réinitialiser manuellement les lignes `in_progress`.
4. Laisser le fencing reprendre les baux expirés ; le fournisseur doit honorer la clé d'idempotence.
5. Surveiller les compteurs jusqu'au retour sous le SLA.

### 3. Dead-letter

1. Consulter uniquement le code d'erreur sûr et le compteur, pas le ciphertext ni le contenu.
2. Identifier la classe d'incident : payload invalide, compte non éligible, nombre de tentatives atteint.
3. Corriger la cause et définir une procédure de requeue avec nouvelle approbation ; aucun replay automatique sans contrôle.
4. Ne jamais copier le payload déchiffré dans un ticket ou un log.

### 4. Fournisseur email indisponible

1. Suspendre la livraison en désactivant le worker, sans supprimer l'outbox.
2. Vérifier quotas, état fournisseur et idempotency-key retention.
3. Après rétablissement, redémarrer progressivement et surveiller retries/dead-letter.
4. Ne jamais remplacer la clé d'idempotence d'un message déjà tenté.

### 5. Rotation HMAC/AES-GCM

1. Ajouter la nouvelle version aux keyrings du service de contrôle et du worker.
2. Basculer la version active pour les nouvelles écritures.
3. Conserver les anciennes versions tant que des jetons/outbox valides les référencent.
4. Révoquer les jetons selon la politique ; re-chiffrer l'outbox si nécessaire avant retrait de l'ancienne clé.
5. Tester une lecture avec chaque version conservée ; ne jamais supprimer une clé uniquement parce qu'elle n'est plus active.

### 6. Restauration / rollback

1. Restaurer PostgreSQL dans un environnement isolé et vérifier le checksum/point-in-time.
2. Déployer l'image applicative compatible avec le head Alembic restauré.
3. Garder le worker email arrêté jusqu'à rapprochement des clés d'idempotence déjà acceptées par le fournisseur.
4. Rejouer uniquement les messages dont l'état et l'idempotence ont été vérifiés.
5. Conserver les sauvegardes chiffrées et tester périodiquement une restauration complète.

## Prérequis avant exploitation réelle

- Créer un rôle PostgreSQL dédié au worker, distinct du rôle client et du rôle opérateur, avec droits minimaux SELECT sur les identités nécessaires et SELECT/UPDATE sur l'outbox.
- Choisir un fournisseur transactionnel et un adaptateur qui applique réellement l'idempotence.
- Injecter les keyrings via KMS/secret manager ; aucune clé dans le dépôt ou les variables de build.
- Déployer le worker comme service séparé sans port public, filesystem read-only, `no-new-privileges`, egress limité au fournisseur et supervision externe.
- Ajouter dashboards, alertes, heartbeat du worker et runbooks validés dans l'environnement cible.

Aucun fournisseur email réel, worker supervisé, dashboard, alerte ou secret de production n'est configuré par ce lot.
