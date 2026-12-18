# R236 — read-only onboarding du serveur (18 décembre 2026)

## Objectif et limites

Ce guide prépare la première inspection du serveur Trader Pro 2.0. Il ne déploie rien, ne crée aucun volume, ne démarre/arrête aucun conteneur, ne modifie aucun fichier du serveur, n'exécute aucune migration et n'appelle aucun broker ou fournisseur cloud.

Budget cible : 0 EUR/mois. Aucun service payant ne doit être activé.

**Ne jamais transmettre dans le chat** : mot de passe SSH, clé privée, token GitHub, fichier `.env`, DSN/base de données, clé API, secret KMS ou sortie de `docker inspect` non filtrée.

## Étape 0 — identifier l'hôte sans changement

Se connecter soi-même au serveur par SSH depuis son terminal local. Ne pas coller de mot de passe ou de clé privée ici.

Exécuter ces commandes de lecture seule :

```bash
printf '\n== OS ==\n'
. /etc/os-release 2>/dev/null && printf '%s %s\n' "$NAME" "$VERSION"
printf '\n== Kernel ==\n'
uname -sr
printf '\n== Identity ==\n'
id
printf '\n== Docker client/server ==\n'
docker version --format 'client={{.Client.Version}} server={{.Server.Version}}' 2>&1 || true
printf '\n== Trader Pro containers ==\n'
docker ps -a --format '{{.Names}}\t{{.Status}}\t{{.Image}}' 2>/dev/null | grep '^trader-pro-' || true
printf '\n== Trader Pro volumes ==\n'
docker volume ls --format '{{.Name}}' 2>/dev/null | grep 'trader-pro' || true
printf '\n== Compose projects ==\n'
docker compose ls 2>/dev/null || true
```

Ces commandes affichent des métadonnées de fonctionnement seulement. Si Docker répond « permission denied », ne pas modifier les groupes ou les permissions : noter le message et demander à l'administrateur du serveur un accès Docker en lecture seule ou une exécution supervisée.

Si aucun conteneur Trader Pro n'existe, arrêter ici. Ne pas créer de volume, ne pas lancer de conteneur et ne pas installer Docker pour cette vérification.

## Étape 1 — préparer l'attestation R236

Le script `scripts/attest_trader_runtime.py` est une sonde en lecture seule. Il utilise uniquement :
- `docker ps -a` pour identifier les conteneurs ;
- `docker volume inspect` pour résoudre le point de montage du volume attendu ;
- `docker inspect` pour lire les montages et la configuration des conteneurs ;
- `/proc/<pid>` pour lire l'UID/GID effectif et l'espace de montage.

Il exige que le conteneur `trader-pro-holdout-evaluator` et le volume dédié existent déjà. **Ne pas inventer le nom du volume et ne pas créer ces ressources pour faire passer le test.**

Quand le vrai nom du volume dédié aura été identifié dans l'inventaire, l'opérateur pourra lancer depuis un checkout de la branche R236 :

```bash
export TRADER_PRO_HOLDOUT_VOLUME_NAME='NOM_EXACT_DU_VOLUME_EXISTANT'
python scripts/attest_trader_runtime.py
unset TRADER_PRO_HOLDOUT_VOLUME_NAME
```

Le nom ci-dessus est un exemple de variable, pas une valeur à copier. Le script ne doit être exécuté que sur le serveur qui héberge réellement les conteneurs Trader Pro. Il ne lit aucun secret applicatif et ne modifie pas les montages.

Le résultat doit être conservé localement. Avant tout partage, vérifier qu'il ne contient pas de nom d'hôte ou d'information interne que l'organisation souhaite garder confidentielle. Ne jamais partager une sortie complète de `docker inspect`.

## Étape 2 — interprétation

- `passed=true` signifie uniquement que les observations présentes satisfont les contrôles du script ; ce n'est pas une certification complète de sécurité ou de production.
- `passed=false` ou un code de sortie non nul signifie qu'une preuve manque ou qu'un contrôle échoue. Ne pas contourner le contrôle.
- `trader-pro-holdout-evaluator` absent, volume absent, conteneur arrêté, montage inscriptible ou volume visible par un worker : arrêt de l'étape et diagnostic avant tout déploiement.
- Un serveur de développement ou un VPS vide ne peut pas prouver l'isolation d'un environnement de production qui n'existe pas encore.

## Ce dont l'équipe a besoin pour continuer

1. Fournisseur et type d'hébergement (VPS, VM, machine dédiée ou autre).
2. Distribution/version Linux et version Docker, si installé.
3. Confirmation qu'un déploiement Trader Pro existe déjà sur cet hôte.
4. Nom exact du volume Holdout existant, seulement s'il a déjà été créé.

Aucun accès SSH, mot de passe ou secret n'est requis dans la conversation. L'utilisateur garde le contrôle de sa session SSH ; les sorties filtrées et non sensibles suffisent pour analyser la suite.

## Interdictions pendant cette phase

- Pas de `docker compose up/down`, `restart`, `prune`, `volume create/rm`.
- Pas de `chmod`, `chown`, modification de groupe Docker, firewall ou configuration SSH.
- Pas de migration PostgreSQL/Neon, pas de connexion Alpaca, aucun ordre Paper/Live.
- Pas de provisionnement Google Cloud/KMS ou d'autre ressource payante.
- Pas de fusion de PR ni modification de `main`.
