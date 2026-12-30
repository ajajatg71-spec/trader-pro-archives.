# Step 5 — `customer_frontend`, Vite 6.4.6, Docker build & PG16/18/19 validation (2026-12-30)

## Contexte et périmètre
- Branche de base : `ci/cloud-build-r241-preflight` (`4cfefd49bad00d81914455ef7662eeb34f3e2931`)
- Patch : `ci/patches/step5-customer-frontend-and-docker.patch`
- SHA-256 : `888698c453bf7bfb782450881e3d3ca643b8d84f2bd331669545dd5a30329527`
- **Important** : les 11 fichiers modifiés localement (+797 / -49) d’une session Antigravity précédente n’étaient **pas accessibles** dans cette VM neuve (non poussés sur GitHub). Ce patch est donc appliqué par-dessus la reconstruction propre de `ci/cloud-build-r241-preflight`.

## Fichiers inclus dans le patch (8 fichiers)
1. `customer_frontend/src/api.ts` — `CustomerApiError` typé (`401/403/404/409/429/503/NETWORK_ERROR`), `logoutAll()`, `refreshCsrf()`, `account(id)`, pagination `limit`/`offset` sur `/positions` et `/orders`, fenêtre `since`/`until` sur `/equity-history`, routes opt-in R218 `requestPaperSync()` et `provisionPaperCredentials()`.
2. `customer_frontend/src/main.tsx` — écran de chargement initial pendant `restoreSession()`, nettoyage immédiat des données au changement de compte (`clearAccountState()`) + garde anti-course R238 (`accountLoadVersion`), bouton **Tout déconnecter**, graphique SVG d’equity inline, fenêtres `7 j` / `30 j` / `90 j`, badge de fraîcheur des snapshots, pagination, bouton **Sync Paper** (lecture seule, affiche `reconciliation_complete: false`), panneau repliable optionnel **Association d’identifiants Alpaca Paper** (effacement immédiat des secrets du DOM/état), cartes de recherche privée enrichies.
3. `customer_frontend/src/style.css` — styles cohérents avec la palette existante et responsive mobile / iPhone Safari.
4. `customer_frontend/package.json` & `customer_frontend/package-lock.json` — **Vite épinglé à `6.4.6`** (corrige les avis critiques `vite <= 6.4.5`).
5. `Dockerfile` — ajout du stage `customer-frontend-build` copié dans `/app/customer_frontend/dist` (sans ce stage, `customer_app` en mode `isolated` renvoyait HTTP 503).
6. `.dockerignore` — exclusion de `customer_frontend/dist/`.
7. `tests/test_customer_frontend_contract.py` — 5 tests de contrat (interdiction des chaînes legacy/externes, couverture API, garde de changement de compte & effacement des secrets, pin Vite >= 6.4.6, préfixe `/customer-assets/assets/`).

## Comment appliquer le patch
Sur la source reconstruite depuis `ci/cloud-build-r241-preflight` :
```bash
git apply --check ci/patches/step5-customer-frontend-and-docker.patch
git apply ci/patches/step5-customer-frontend-and-docker.patch
```

## Validations exécutées (locales)
### Frontend & Backend client
- `npm run typecheck` (`tsc -b --pretty false`) : **PASS**
- `npm run build` (Vite 6.4.6) : **PASS** (`index.html` 0.61 kB, CSS 10.04 kB, JS 218.55 kB)
- `npm audit --audit-level=high` : **found 0 vulnerabilities**
- Static safety grep R215 + préfixe `/customer-assets/assets/` : **PASS**
- `pytest -q tests/test_customer_frontend_contract.py` : **5 passed**
- `pytest -q tests/test_r120_customer_host_boundary.py tests/test_r215_customer_frontend.py tests/test_r120_customer_auth.py tests/test_r120_b2_d_customer_api.py tests/test_r120_b2_g_deployment_preflight.py tests/test_r120_customer_host_mount_isolation.py` : **63 passed, 1 warning**
- Vérification HTTP E2E locale contre `customer_frontend/dist/` (login invalide `401`, login valide `200`, isolation A=`SPY` / B=`QQQ`, CSRF `403`, sync `202` avec `reconciliation_complete: false`, recherche `201`, logout `200`, blocage `/login`, `/api/orders`, `/assets/app.js` `404`) : **PASS** *(le sous-agent navigateur interactif ayant été annulé, la recette visuelle Chromium reste à exécuter).*

### PostgreSQL 16, 18 et 19 (Docker local)
| Contrôle | PG16 | PG18 | PG19 |
|---|---|---|---|
| `alembic heads` (tête unique) | `f238b3e4c901` | `f238b3e4c901` | `f238b3e4c901` |
| `alembic upgrade head` | **PASS** | **PASS** | **PASS** |
| R238 `FORCE RLS` & privilèges minimaux (`broker_event_quarantine`) | **PASS** | **PASS** | **PASS** |
| R221 + R227 (`session_user` anti-usurpation) | **4 passed** (1.56s) | **4 passed** (1.51s) | **4 passed** (1.77s) |
| Backup & restore (`pg_dump` → `pg_restore`, tables `public`) | **32 → 32 PASS** | **32 → 32 PASS** | **32 → 32 PASS** |

### Écarts de base constatés (sans les 11 fichiers locaux manquants)
- `tests/test_customer_paper_sync_queue_postgres.py` : **4 failed** (`SET LOCAL ROLE trader_customer_paper_control_worker` refusé pour le rôle worker R219).
- `tests/test_r238_postgres_concurrency.py` : **1 failed** (`permission denied for table customer_paper_worker_heartbeats` — la politique `r238_paper_control_worker_heartbeat_self` et son `GRANT` ne sont pas dans la migration `f238b3e4c901`, uniquement appliqués dynamiquement en CI).

### Infrastructure
- `docker build -t trader-pro:local-check .` : **PASS** (build des deux frontends + runtime Python 3.12 non-root `10001:10001`).
- Smoke test conteneur `TRADER_CUSTOMER_HOST_MODE=isolated` : `/health=200`, `/=200` (`no-store`), `/login=404`, `/api/orders=404`, `/assets/app.js=404`, `/customer-assets/assets/index-DFR0Cknj.js=200` — **PASS**.
- `docker compose config -q` : **PASS**.
- Vérification logique `cloudbuild.yaml` (SHA-256 archive R99 + 11 paires du patch R101) : **PASS**.

## Garde-fous respectés
- Aucun merge dans `main`, aucune modification des PR #13 / #14.
- Aucun déploiement, aucun ordre réel/Paper envoyé, aucune opération Neon distante.
- Aucun secret ajouté au dépôt.
