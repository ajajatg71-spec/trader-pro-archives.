# Trader Pro 2.0 — R120 SaaS readiness architecture and security gate

Date: 2026-11-29
Branch: `ci/r120-saas-readiness`
Base: R119 validated branch, commit `3288433bb7e80e851e4b41d223914e201d0795d6`
Status: **ARCHITECTURE BASELINE RECORDED — R120 IDENTITY, TENANT ISOLATION AND RLS FOUNDATIONS IMPLEMENTED AND CI-VALIDATED IN ISOLATION — NOT DEPLOYED**

## 0. Executive decision

R120 establishes the production-readiness architecture and acceptance gates. It does not expose a public registration endpoint, change a production database, deploy infrastructure, configure billing, or enable broker execution.

The validated R115–R119 controls are carried forward as existing constraints:
- Atomic operator authentication attempt reservation in PostgreSQL.
- Persistent user login throttling, fail-closed when its store is unavailable.
- Persisted TOTP replay protection, consumed atomically before issuing a session.
- Environment preflight checks PostgreSQL DSN identity and minimum TOTP entropy.
- R119 public Portfolio Lab demo and browser-local CSV analysis.
- Existing runtime CI baseline: non-root container, read-only root filesystem, health check and persistent state volume.

## 1. Verified baseline and known limitations

### Existing security controls

The R115 audit and R119 validation record establish the controls listed above. The R119 full CI run is green on PostgreSQL 16, Python regression, TypeScript/Vite, JavaScript tests and Docker runtime smoke checks.

### Known limitation: session revocation

The current session cookie is signed from application/TOTP configuration. Global logout persists `revoke_before` in the mounted application state volume. The current Compose topology is single-instance. This is **not** a multi-replica session-revocation design.

**Gate:** do not horizontally scale authenticated application replicas until revocation state is stored in a shared transactional database or equivalent strongly consistent shared store and concurrency tests prove immediate cross-replica invalidation.

### Other items not yet evidenced as implemented

This repository's validated notes do not prove a complete customer SaaS lifecycle: public self-service registration, verified email, password recovery, account deletion/export, tenant isolation, billing/subscription lifecycle, abuse controls, or production observability. These must be designed and tested; do not assume they exist.

## 2. Target architecture decisions

### ADR-120-01 — tenant and ownership model

Use one customer identity per user account for the initial SaaS release. Every customer-owned row must have a non-null `owner_user_id` (or an explicit tenant identifier with a membership relation) and all reads/writes must be scoped server-side from the authenticated principal.

Rules:
1. Never accept the effective owner/tenant ID from an untrusted request body, query parameter or browser state.
2. Resolve principal from a validated session on the server, then inject it into service/repository operations.
3. Enforce ownership in repository queries and, where practical, PostgreSQL row-level security as defense in depth.
4. For updates/deletes, use owner-scoped predicates in the same SQL statement; do not fetch by object ID and authorize later.
5. Apply the same rules to exports, background jobs, websocket/event streams, caches, object storage keys and audit history.
6. Cross-tenant requests should not reveal object existence; return the same not-found behavior for foreign IDs.
7. The public synthetic Portfolio Lab demo remains anonymous and isolated from customer data. CSV parsing remains in-browser; no upload endpoint is introduced.

No multi-user organization/team workspace is included in the first release. If introduced later, it requires explicit tenant membership, roles and invitation lifecycle.

### ADR-120-02 — identity and session lifecycle

Preserve the validated persistent login throttle and TOTP replay protection. Before public registration:
- Add email verification with short-lived, single-use, hashed tokens.
- Add password recovery with short-lived, single-use, hashed tokens; recovery must revoke existing sessions.
- Add explicit account disable/suspension and deletion lifecycle.
- Use Argon2id (or a reviewed equivalent) for password hashes with versioned parameters and rehash-on-login.
- Keep MFA enrollment/recovery separate from login; recovery codes must be one-time, hashed at rest and shown only once.
- Use Secure, HttpOnly, SameSite cookies; enforce HTTPS and CSRF protection for state-changing cookie-authenticated requests.
- Rotate session identifiers after login, MFA completion and privilege changes.
- Persist session records/revocation in PostgreSQL (or a shared strongly consistent store), with session ID hash, user ID, created/last-seen/expiry/revocation timestamps and credential/session version. Never store bearer session secrets in plaintext.
- Global logout and credential changes must invalidate sessions across all replicas immediately.
- Define absolute and idle expiry; avoid indefinite sessions.
- Rate-limit registration, verification, recovery and MFA endpoints using persistent atomic counters. Do not rely on process-local dictionaries.

Do not weaken R115–R117 fail-closed behavior to improve availability.

### ADR-120-03 — authorization and operator separation

Customer roles for first release: `user` and `support_readonly` only if support access is actually required. Operator/admin credentials remain a separate trust domain from customer credentials.

- No customer endpoint may invoke operator-only actions.
- Support access is denied by default; if later approved, require time-bounded elevation, reason, MFA, audit event and read-only scope.
- No staff impersonation without a separate approved, audited design.
- Secrets, signing keys and MFA seeds must never be returned by APIs or written to logs.

### ADR-120-04 — data protection and privacy

Classify data before enabling signup:
- Identity/contact data: minimal collection, purpose and retention defined.
- Portfolio/imported data: customer-owned, private by default, tenant-scoped.
- Authentication/security events: minimize IP/user-agent retention; store keyed hashes where correlation is required and define expiry.
- Financial/broker credentials: encrypted with a managed key outside the database; never return after write; never include in logs, backups exports or analytics.
- Public demo data: synthetic only.

Required lifecycle controls: data export, account deletion with documented cascade/retention exceptions, retention schedules, privacy notice, consent/cookie review where applicable, breach response and backup expiry. Legal review is required for GDPR obligations and any financial-services claims.

### ADR-120-05 — secrets and configuration

- Production secrets must be injected from a managed secret store at runtime, never committed to Git, baked into images, placed in frontend bundles or printed by diagnostics.
- Separate dev, CI, staging and production credentials and signing keys.
- Rotation procedure must cover rollback, key versioning and session invalidation.
- CI uses synthetic disposable secrets only.
- Alpaca Paper keys are not part of R120; no real keys are present or required.
- Live trading remains disabled and requires a separate approval gate and risk review.

### ADR-120-06 — observability and operations

Structured logs must include request ID, route, status, latency and safe error class, but exclude passwords, cookies, authorization headers, TOTP values, API keys, raw imported CSV rows and full portfolio payloads.

Minimum production signals:
- request rate, latency percentiles and 4xx/5xx rates;
- authentication failures, throttling and MFA/recovery events;
- database pool saturation, migration state and query failures;
- worker queue age/failures (before background jobs are enabled);
- container restarts, CPU/memory/disk and health status;
- backup age, backup verification and restore drill result.

Alerting requires ownership, severity, runbooks and an escalation path. A health endpoint must not expose internal config, DB credentials, secret values or customer data.

### ADR-120-07 — deployment topology

Do not scale beyond one authenticated app instance until shared session/revocation semantics, rate-limit storage, job idempotency, cache isolation and migration coordination are proven.

Before production:
- TLS termination and trusted-proxy configuration are explicit.
- Database is private-network-only with least-privilege app/migration roles.
- Migrations are a controlled release step with backup/rollback plan; app startup must not race migrations across replicas.
- Backups are encrypted, off-host, retention-controlled and periodically restored into an isolated environment.
- Container remains non-root and read-only; writable paths are explicit volumes.
- Add dependency/image scanning, pinned action versions and an SBOM/provenance process.

## 3. Threat model and mandatory test cases

| Threat | Required control | Release evidence |
|---|---|---|
| IDOR / cross-user data leak | Server-derived owner scope; DB RLS defense in depth | Two-user matrix for every customer resource; foreign IDs return not-found |
| Session theft/replay | Secure cookie, rotation, expiry, server-side revocation | Replay, logout, password change and cross-replica revocation tests |
| CSRF | SameSite plus CSRF token/origin checks | State-changing cross-origin requests rejected |
| Credential stuffing | Atomic persistent rate limits, generic responses | Parallel login/recovery tests across app workers |
| TOTP replay | Existing persisted monotonic counter | Concurrent same-counter acceptance exactly once |
| Recovery-token replay | Hashed, one-time, expiring token | Concurrent reuse exactly one success |
| Secret leakage | Secret manager, redacted logs, response allowlists | Automated log/response/image scan |
| Tenant leakage via cache/jobs/files | Owner-scoped keys and job principal | Cross-user cache, export, storage and async-job tests |
| Database compromise | Least privilege, encryption, backup protection | Role grants audit and restore drill |
| Abuse / resource exhaustion | Per-account/IP limits and quotas | Load/abuse tests and bounded resource use |

## 4. R120 implementation work packages

R120 is split into reviewable sub-gates; do not combine all changes in one patch.

1. **R120-A — source reconstruction and inventory:** reconstruct the exact R119 source from checksum-pinned inputs; inventory all models, routes, repositories, session code, background jobs and external data sinks. Produce a route/resource ownership matrix.
2. **R120-B — tenant isolation:** add owner scoping to one resource family at a time; add two-user isolation tests and PostgreSQL RLS only after repository behavior is explicit.
3. **R120-C — shared session lifecycle:** design and implement DB-backed session/revocation; test concurrent rotation, logout-all and multi-worker behavior.
4. **R120-D — account lifecycle:** verified signup, recovery, account disable/delete/export, anti-abuse limits and audit trail.
5. **R120-E — operational readiness:** structured redacted logs, metrics, alerts, runbooks, secret injection and backup restore rehearsal.
6. **R120-F — release gate:** security review, privacy/legal review, threat-model test evidence, deployment rollback rehearsal and explicit owner approval.

Every sub-gate must have its own patch, targeted tests, full CI and immutable evidence. If source reconstruction or a baseline checksum fails, stop; do not patch an uncertain tree.

## 5. Acceptance criteria before any public production launch

- [ ] Route/resource inventory is complete and every private resource has an owner scope.
- [ ] Two-user negative authorization tests cover every resource and API path.
- [ ] Shared persistent sessions and revocation work across at least two app workers.
- [ ] CSRF, cookie flags, HTTPS/proxy and session expiry tests pass.
- [ ] Signup, verification, recovery, MFA enrollment/recovery and account deletion are tested end to end.
- [ ] Persistent rate limits are atomic across workers and fail closed.
- [ ] No secrets or personal/financial payloads appear in logs, errors, analytics or frontend assets.
- [ ] Database roles, RLS policies (if used), migrations and backup/restore have been independently reviewed.
- [ ] Observability dashboards, alerts and incident runbooks are operational.
- [ ] Security, GDPR/privacy and financial-promotion/compliance reviews are signed off.
- [ ] Separate approval exists for any broker integration; Live trading remains disabled by default.

## 6. Explicitly out of scope

- No merge to `main`.
- No Neon Production access or schema mutation.
- No public deployment, DNS change or customer signup opening.
- No billing provider connection or paid subscriptions.
- No Alpaca API key configuration, broker calls or orders.
- No Live trading.
- No claim that the system is currently production-ready or legally cleared.

## 7. État d'implémentation vérifié — 30 novembre 2026

La branche `ci/r120-saas-readiness` a maintenant franchi le contrôle R120 complet #121 sur PostgreSQL 16 isolé.

### Socle multi-tenant R120 — terminé pour le périmètre technique B1 à B2-G

Les sous-lots suivants sont implémentés et leurs portes CI ont été franchies :

1. **B1 — identité et comptes :** tables utilisateurs, comptes de trading Alpaca Paper et enveloppes de secrets chiffrés.
2. **C1 — sessions persistées :** sessions opaques stockées sous forme d'empreinte, expirations inactive/absolue, révocation et version de credentials.
3. **C2 — authentification client :** Argon2id, throttling persistant fail-closed, cookie Secure/HttpOnly/SameSite Strict, CSRF lié à la session et contrôle d'origine HTTPS.
4. **B2-A/B — propriété et dépôts :** clés d'appartenance et opérations scoped par contexte de compte ; les lignes historiques NULL restent non attribuées.
5. **B2-C — recherche privée :** registre par propriétaire avec identité de famille séparée et clé étrangère RESTRICT.
6. **B2-D — API client :** liste blanche de lecture des comptes, ordres, positions et historique de valeur, plus pré-enregistrement privé de recherche ; aucune route d'ordre ou d'action opérateur.
7. **B2-E — PostgreSQL :** FORCE RLS sur 14 tables, rôle client distinct non-superuser/non-BYPASSRLS/NOINHERIT, droits limités et contexte tenant transactionnel.
8. **B2-F — composition FastAPI :** fabrique de session d'authentification distincte de la fabrique de données restreinte ; limiteur persistant ; routeur client opt-in.
9. **B2-G — prévol de déploiement :** origine HTTPS canonique, DSN PostgreSQL, identifiants séparés et CIDR de proxy de confiance validés avant activation.
10. **Contrôles HTTP multi-tenant :** deux utilisateurs synthétiques ; données privées séparées ; les identifiants de compte/ordres d'un autre tenant renvoient 404.

**Preuve consolidée :** [R120 run #126](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46490983770), commit `57bb2b4201c2254a0351ade86f4ec2a3c8585648`, conclusion `success`.

- Chaîne Alembic complète sur PostgreSQL 16 jusqu'à `7d120d1a2026`.
- Tests ciblés R120 : **129 réussis, 1 avertissement de dépréciation non bloquant, 0 échec**.
- Le script HTTP dédié confirme que chaque tenant ne voit que son compte Alpaca Paper et sa famille de recherche ; les identifiants de compte et d'ordres étrangers sont masqués par 404.
- La suite B2-F couvre en complément les listes compte/ordres/positions/equity/recherche, le contexte RLS réutilisé, les lignes historiques NULL, les réponses filtrées et le CSRF.
- Inventaire statique : **294 fichiers source, 72 routes, 17 montages de routeur, 25 candidats modèles SQLAlchemy, 387 candidats de sorties externes, 0 erreur d'analyse AST**.
- Artefact de preuve : `trader-pro-r120-source-inventory`, ID `15346360188`, SHA-256 `024480cafa416d4a4f532e5f2dc66265aa1e2e292753fc1c3ebea1b916c3a157`.
- Le paquet source de revue isolée a également été extrait et son SHA-256 vérifié contre son manifeste : `9f8e7abccaee86fcb9aa3f00d8f6203f70787aaf810cb7e287075a16b0764314`.

Le périmètre technique R120 **B1/C1/C2/B2-A à B2-G est donc terminé et validé en CI**. Cela ne signifie pas que le produit SaaS complet est prêt à ouvrir au public.

### R120-D1/D2 — jetons d'action et outbox email — 30 novembre 2026

Le code ajoute le registre de jetons HMAC et la boîte d'envoi chiffrée décrits dans [R120-D1/D2](R120-D1-D2-IMPLEMENTATION.md), avec migration additive `7d120d1a2026`. Les tables sont réservées au plan de contrôle et explicitement inaccessibles au rôle `trader_customer_runtime`.

La validation PostgreSQL CI [run #125](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46437587892) est **PASS** : head Alembic `7d120d1a2026`, 123 tests réussis, un avertissement non bloquant, rôle client privé de ces tables et concurrence de consommation vérifiée. Aucune livraison par fournisseur réel ni activation publique n'a été effectuée.

### R120-D3/D4/D5 — routes, worker email et transitions de compte — 30 novembre 2026

Le routeur optionnel `customer_lifecycle.py` ajoute cinq parcours : inscription, renvoi de vérification, vérification à usage unique, demande de récupération et changement de mot de passe. Il exige une origine HTTPS exacte, JSON, un limiteur persistant fail-closed, des keyrings HMAC/AES-GCM versionnés et un signal explicite de préparation du service email. Les réponses d'inscription/récupération sont génériques pour limiter l'énumération. Les liens portent le jeton dans le fragment URL, pas dans la query string.

Le worker `customer_email_worker.py` est indépendant du routeur et du fournisseur. Il déchiffre en mémoire, vérifie l'état de compte, transmet une clé d'idempotence et ne persiste que des codes d'erreur expurgés. La livraison reste **at-least-once** ; le fournisseur futur doit garantir l'idempotence. Aucun adaptateur ni secret de fournisseur n'est inclus.

Le service interne `customer_lifecycle_admin.py` permet, après autorisation injectée par l'appelant, les transitions vers `suspended` ou `deletion_pending`, avec révocation des sessions/jetons, annulation des emails en attente et audit transactionnel. Aucune route publique d'administration et aucune suppression physique. Un email déjà accepté par le fournisseur avant une suspension ne peut pas être rappelé ; l'annulation porte sur la file et les reprises futures.

**Validation : 6 tests locaux réussis sur SQLite ; le workflow R120 #126 est vert avec 129 tests au total et l'inventaire confirme 72 routes / 17 montages / 0 erreur AST.** La suite D3/D4/D5 utilise des fixtures SQLite et un fournisseur simulé ; PostgreSQL 16 valide en parallèle la chaîne Alembic, les droits RLS et l'isolation du plan de contrôle. Les routes ne sont pas montées par défaut : `TRADER_CUSTOMER_LIFECYCLE_ENABLED=false`, aucun keyring de production et aucun fournisseur email réel.

### R120-D6 — export et suppression contrôlée

La conception du périmètre d'export, des exclusions de secrets, des contrôles d'accès, du gel de conservation et de la suppression physique est détaillée dans [R120-D6](R120-D6-EXPORT-AND-DELETION-DESIGN.md). Le service interne allowlisté `customer_data_export.py` est validé dans [R120 #128](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46493131725) : 2 tests de propriété/exclusion des secrets réussis, intégré à une suite globale de 133 tests. Aucune route d'export et aucune purge physique ne sont exposées ; les durées et exceptions attendent une validation juridique.

### R120-E1 — readiness et logs sûrs

Le contrôle `/health` reste la liveness ; `/ready` vérifie uniquement la disponibilité PostgreSQL et renvoie un statut générique fail-closed. Le worker email expose des compteurs de lot sans PII. La validation [R120 #127](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46492431428) est **PASS : 131 tests**, 1 avertissement non bloquant. La validation [R120 #133](https://github.com/ajajatg71-spec/trader-pro-archives./actions/runs/46496806690) est **PASS : 136 tests**, 1 avertissement non bloquant. Le service mesure les messages dus (les retries planifiés dans le futur ne déclenchent pas le SLA), les baux expirés et les dead-letter sans exposer de PII. Dashboards, alertes réelles, métriques persistantes et supervision hébergée restent ouverts.

### Portes encore ouvertes avant un SaaS public

**R120-D — cycle de vie client :** création contrôlée de comptes, émission et consommation de liens de vérification email, récupération/réinitialisation de mot de passe, révocation des sessions lors d'un changement d'identifiants, suspension, export et suppression avec politique de conservation. Aucune inscription publique n'est activée.

**R120-E — exploitation :** logs structurés et expurgés, métriques, tableaux de bord, alertes, procédures d'incident, rotation réelle des secrets, vérification des sauvegardes et exercice de restauration depuis un environnement de déploiement.

**R120-F — décision de mise en service :** revue indépendante des routes et flux de données, tests d'abus et de charge, vérification du reverse proxy réellement utilisé, revue sécurité/confidentialité/GDPR et conformité des communications financières, plan de rollback et approbation explicite.

### Contraintes toujours actives

- `TRADER_CUSTOMER_API_ENABLED` et `TRADER_CUSTOMER_LIFECYCLE_ENABLED` restent désactivés par défaut ; le prévol CI n'est pas un test du reverse proxy hébergé.
- Les secrets et DSN de CI sont synthétiques/éphémères. Aucun secret de production ou accès Neon Production n'a été utilisé.
- Aucune clé Alpaca réelle n'a été configurée dans ce lot ; aucun ordre, annulation ou modification d'ordre n'a été exécuté.
- Aucune mise en production, ouverture DNS, facturation ou fusion vers `main`.
- Le mode Live reste désactivé.

Le prochain chantier n'est donc pas de refaire B1 à B2-G ni D1/D2/D3/D4/D5/D6/E1/E2 : il est de finaliser D6 (réauthentification, endpoint, export chiffré et rétention), puis R120-E3 (observabilité hébergée, worker supervisé et restauration) et R120-F (revue de sortie indépendante).
