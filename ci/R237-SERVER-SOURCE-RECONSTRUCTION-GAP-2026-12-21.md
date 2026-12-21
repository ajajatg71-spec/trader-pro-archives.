# R237 — écart d'inventaire entre le checkout R236 et la source reconstruite

Date de constat : 21 décembre 2026  
Serveur : VM Debian 13 communiquée par l'opérateur  
Branche auditée : `fix/r236-holdout-attestation-kms-ci`  
HEAD observé : `345c56f5360f37745c96fb54e3fdf2f8022f829d`

## 1. Résultats bruts transmis depuis le serveur

La commande d'inventaire exécutée par l'opérateur a retourné :

| Mesure | `/opt/trader-pro/source-r236` | `/opt/trader-pro/reconstructed-r236-audit` |
|---|---:|---:|
| Fichiers | 437 | 476 |
| Fichiers Python | 82 | 246 |
| Fichiers dont le nom commence par `test_` | 38 | 103 |
| Fichiers sous un chemin `versions` | 1 | 16 |
| `alembic.ini` | absent | présent |
| `Dockerfile` | absent | présent |
| `compose.yaml` | absent | présent |
| `requirements.txt` | absent | présent |

Ces valeurs sont des comptages bruts de `Path.rglob("*")`. Le checkout Git contient un répertoire `.git`; les deux arbres peuvent également contenir des fichiers auxiliaires. Il faut donc refaire un inventaire normalisé en excluant `.git`, caches Python/Pytest, environnements virtuels et dépendances vendored avant de traiter les totaux comme une comparaison exacte.

## 2. Interprétation sûre

- Le checkout R236 est un dépôt de travail et d'intégration CI, pas à lui seul la source applicative complète.
- L'arbre reconstruit sur le serveur contient manifestement davantage de modules Python, de tests, de migrations et de fichiers de configuration.
- Il est interdit de fusionner les deux arbres par copie récursive ou de remplacer l'un par l'autre sans comparaison par chemin et empreinte.
- Les migrations ne doivent pas être exécutées pendant cet audit. Aucun conteneur applicatif ne doit être lancé et aucun flux Alpaca/Paper/Live ne doit être démarré.

## 3. Source de vérité de reconstruction

Le workflow `.github/workflows/r120-saas-inventory.yml` reconstruit explicitement la source vérifiée à partir de l'archive `Trader-Pro-2.0-R99-neon-cloud-preflight-2026-11-26.zip`, contrôle son SHA-256 attendu :

```
0c7fd14d173db29080786a8397ef736584ab9792d273a4ff677ddc6844a3740d
```

Puis il applique, dans un ordre défini, les overlays R113, patches R114/R115/R116/R213, frontend R114 et payloads ultérieurs. Le workflow vérifie ensuite des fichiers applicatifs précis avant d'installer les incréments R119/R120. Le simple contenu du checkout R236 n'est donc pas le produit reconstruit final.

## 4. Prochaine validation sur la VM

1. Vérifier le SHA-256 de l'archive locale contre la valeur de référence ci-dessus.
2. Produire des manifestes normalisés (chemins relatifs + SHA-256) pour l'archive extraite et le checkout R236, en excluant les métadonnées et caches.
3. Vérifier l'ordre des overlays et patches du workflow, sans les appliquer sur les arbres de référence.
4. Construire un troisième arbre de travail isolé, sans écraser `source-r236` ni `reconstructed-r236-audit`.
5. Appliquer les incréments uniquement dans cet arbre isolé avec contrôles de checksum, `patch --dry-run` et tests ciblés.

## 5. État de validation et garde-fous

- Les 21 tests R236 mentionnés dans la PR sont des tests ciblés locaux (10 attestation hôte + 11 adaptateur KMS simulé).
- La CI R236 n'a pas été exécutée sur le HEAD indiqué ; le dernier R628 vert est antérieur à cette branche et ne valide pas ce HEAD.
- La VM est en Debian 13 ; Docker a été installé et son service a été vu actif dans les captures, mais aucun déploiement Trader Pro n'est attesté.
- Aucun accès SSH direct depuis ChatGPT n'est établi. Les commandes sur la VM doivent être exécutées par l'opérateur.
- Budget cible : 0 EUR/mois. Aucun nouveau service, API payante, ressource cloud, KMS réel, migration Neon ou opération broker n'est autorisé par ce rapport.

**Décision :** conserver les deux arbres intacts. La reconstruction canonique est celle du workflow, dans un répertoire de travail distinct, après vérification des empreintes et de l'inventaire normalisé.
