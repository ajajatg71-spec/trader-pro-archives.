# R120-D6 — conception de l'export et de la suppression contrôlée des données client

Date : 30 novembre 2026  
Statut : **service interne owner-scoped et enveloppe AES-256-GCM ; ledger D6 sous FORCE RLS validé en CI PG16/18 ; aucune route publique ni suppression physique**.

## 1. Objectifs et limites

D6 doit offrir au titulaire du compte un export portable de ses données et un parcours de demande de suppression. Le processus doit préserver les preuves financières et les obligations de conservation applicables, sans transformer une demande utilisateur en purge immédiate.

Le périmètre juridique exact, les durées de conservation, les exceptions (obligations comptables, litiges, prévention de fraude, positions/orders en cours) et les responsabilités de responsable/sous-traitant doivent être approuvés avant activation. Ce document est une conception technique, pas un avis juridique.

## 2. Périmètre d'export proposé

L'export JSON versionné contiendra uniquement les données explicitement liées à l'utilisateur :
- identité de base : identifiant, email normalisé, état, date de vérification et dates de création/mise à jour ;
- comptes : broker, environnement Paper, libellé, état, compte par défaut et identifiant fournisseur lorsqu'il appartient au titulaire ;
- configurations de stratégie : nom, paramètres, activation et dates ;
- ordres et fills : identifiants client/courtier, instrument, côté, quantité, notionnel, prix, frais, état et horodatages ;
- snapshots de compte et de positions : valeurs, quantités, sources et horodatages ;
- propositions de stratégie : paramètres de décision, signaux et résultats, en excluant les payloads d'exécution internes non nécessaires ;
- familles de recherche privées : manifeste, protocole, résultats ajustés et provenance appartenant au titulaire ;
- synthèses de réconciliation : compteurs, état, dates et empreinte de preuve, sans secrets de connexion.

Chaque jeu de données doit être filtré par `owner_user_id` ou par les identifiants de comptes possédés. Les lignes historiques dont le propriétaire est NULL ne doivent jamais être attribuées par supposition.

## 3. Exclusions de sécurité

Ne jamais inclure dans l'archive :
- hash de mot de passe, cookies, sessions, hashes CSRF, jetons de vérification/récupération ;
- clés Alpaca, ciphertext, nonce ou clés enveloppées de `broker_credentials` ;
- payloads de l'outbox email, clés HMAC/AES-GCM, secrets d'environnement ;
- compteurs anti-abus, état TOTP opérateur, coupe-circuit global et identifiants d'autres tenants ;
- événements bruts de webhook ou traces opérateur sans revue de nécessité et de minimisation.

Les identifiants et secrets d'authentification restent révocables, non exportables.

## 4. Parcours d'accès et livraison

- Requête authentifiée sur la session client, vérification CSRF/Origin HTTPS et réauthentification récente.
- Limitation persistante par utilisateur ; audit de la demande sans copier le contenu exporté dans les logs.
- Génération asynchrone si le volume dépasse le seuil synchrone ; archive chiffrée, téléchargement à usage unique, URL courte durée et suppression automatique de l'artefact temporaire.
- Jamais d'archive envoyée en pièce jointe email.
- Manifest versionné avec nombre de lignes, dates de génération et SHA-256 ; pagination ou limite dure pour empêcher l'épuisement mémoire.
- Toute erreur doit être générique côté client et ne pas divulguer l'existence d'autres identités.

## 5. Parcours de suppression

1. Le client authentifié confirme explicitement sa demande après réauthentification.
2. Transition atomique vers `deletion_pending`, blocage de l'accès et des nouvelles opérations, révocation sessions/jetons et arrêt des emails en attente.
3. Vérification des positions, ordres, litiges, obligations de conservation et autres bases légales de rétention.
4. Si une fermeture de compte broker ou une liquidation est nécessaire, elle relève d'un workflow distinct et d'une autorisation explicite ; aucune opération broker automatique.
5. À la fin du délai et après validation, supprimer ou anonymiser les données personnelles qui peuvent l'être, conserver séparément les écritures légalement requises avec accès restreint et justification documentée.
6. Appliquer la politique d'expiration des sauvegardes et archives ; tracer l'achèvement sans conserver les données supprimées dans les journaux.

Aucune durée fixe n'est codée avant validation juridique. Une demande de suppression ne doit jamais effacer les historiques d'ordres/fills qui doivent légalement être conservés.

## 6. États et contrôles

- `active -> deletion_pending` et `suspended -> deletion_pending` sont déjà couverts par D5.
- D6 devra ajouter les états de workflow de traitement (ex. `review_required`, `retention_hold`, `purge_approved`, `completed`) dans un registre dédié, avec acteur, motif codé, échéance et preuve d'approbation.
- Séparer l'approbation support, conformité et opérations ; aucune auto-approbation.
- Test obligatoire de non-divulgation inter-tenant, de conservation des données sous gel légal, d'export exhaustif et d'impossibilité d'exporter des secrets.
- La suppression physique doit rester désactivée par défaut jusqu'à l'approbation des politiques, au runbook et au test de restauration.

## 7. Implémentation interne initiale

`customer_data_export.py` fournit `build_customer_data_export(db, user_id=...)`, sans route HTTP. Le service dérive les comptes depuis `owner_user_id`, filtre tous les datasets par ces comptes, filtre les familles de recherche par propriétaire direct, applique une allowlist explicite de colonnes, exclut credentials/sessions/tokens/outbox et `strategy_proposals.pending_payload`, convertit UUID/Decimal/datetime en JSON et impose une limite par dataset.

Tests locaux ciblés : **27 passed** (isolation, chiffrement, intégrité, exclusion des secrets, y compris variantes de noms de champs, et limites). Le test utilise SQLite ; la validation [R120 #128](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46493131725) est **PASS** avec 133 tests au total. PostgreSQL 16 valide séparément la chaîne de migrations, RLS et les privilèges du rôle client. Le service reste interne : aucune route, archive, URL de téléchargement, politique de conservation ou suppression physique n'est activée.

D5 fournit la transition `deletion_pending`, la révocation et l'audit. La suite D6 (réauthentification, export asynchrone chiffré, téléchargement éphémère, registre de rétention, approbation et purge légale) reste distincte.


## Addendum R165 — ledger D6 et exclusion renforcée des secrets (1 décembre 2026)

Validation CI : [R120 #268 — PG16/PG18 SUCCESS](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46547421668).

La validation R120 #268 confirme sur PostgreSQL 16 et 18 la migration `9f120e3a2026`, qui ajoute le registre `customer_export_jobs` :
- états bornés (`queued`, `running`, `ready`, `failed`, `revoked`, `expired`), compteurs d'essais et baux ;
- contraintes d'intégrité sur les références d'objet opaques, le hash et la taille du ciphertext, les dates d'expiration/révocation et les codes d'échec ;
- index de file, propriétaire et bail ; un seul job actif par propriétaire ;
- FORCE RLS ; aucun droit d'accès accordé au rôle client ni au worker email.

Le contrôle d'archive parcourt récursivement les clés JSON et rejette aussi les variantes de casse et de séparateurs pour les mots de passe, secrets, credentials, tokens, clés privées, cookies, CSRF, TOTP/MFA, URL de base et chaînes de connexion.

**Limite importante :** ce registre est une fondation de contrôle, pas un service d'export livrable. Aucun rôle worker D6, KMS/secret manager, stockage objet privé, route authentifiée, réauthentification, jeton de téléchargement à usage unique, URL éphémère, purge ou rétention hébergée n'est encore activé. La suppression physique reste interdite tant que les obligations de conservation et les gels légaux ne sont pas traités.
