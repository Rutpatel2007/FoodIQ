# FoodIQ Product Architecture and Strategy

Version 2.0.0-rc1 · 2026-12-02 · Schema `p21a_users_sessions_audit`

## 1. Product strategy (Productisation 1)

**Proposition.** FoodIQ is an evidence-backed financial intelligence and comparability platform. It helps research professionals do three things:

- validate company disclosures;
- compare financial performance on a defensible basis;
- produce reproducible research.

### Primary customer segment for launch

The launch segment is **equity research analysts and small buy-side or advisory research teams covering Indian consumer internet**. They already read Eternal's and Swiggy's shareholder letters every quarter. These two groups were not chosen:

- Corporate strategy and business intelligence teams need wider company coverage than two firms.
- Journalists need speed more than reproducibility.

### Initial use case (the one workflow made reliable first)

An analyst compares the historical performance of Eternal and Swiggy. Instead of searching the letters, rebuilding definitions and re-checking arithmetic, FoodIQ lets them:

1. retrieve the evidence;
2. check each metric's definition;
3. run the comparability engine;
4. inspect structural breaks;
5. generate a validated report;
6. audit published claims.

### Problem validation status: not validated externally

- No interviews with intended users have taken place.
- No pilot users or usage data exist.
- No evidence of willingness to pay exists.

Every product-market statement in this document is a hypothesis.

The customer-discovery plan to run before any external launch:

| Question | How to answer it |
|---|---|
| Who has the problem? | 8–12 interviews: sell-side analysts, buy-side analysts, an advisory team, an investment-research editor |
| How do they solve it today? | Ask for a recent comparison or claim check and its spreadsheet |
| How much manual work is it? | Timed observation of one claim check and one two-company comparison done by hand |
| Where do errors occur? | Review their last comparison against FoodIQ's verdicts |
| What evidence do they need? | Rank page citation, definition text, calculation inputs and break notes |
| What would they pay for? | Which deliverable (report, claim audit, registry access), and at what price anchor |
| What blocks adoption? | Coverage (two companies), data freshness, security review, export formats |

### Measurable outcomes

Baselines from FoodIQ itself were measured on 2026-12-02. Baselines for doing the same work by hand still need the interviews above.

| Outcome | FoodIQ today (measured) | Manual baseline |
|---|---|---|
| Time to verify a numerical claim | Engine evaluation is under 1 s once the claim's checks are entered. Writing the checks is manual analyst work and has not been timed | Not measured |
| Time to produce a two-company comparison report | Cross-company report generated and validated in about 0.33 s (median, test copy) | Not measured |
| Share of numerical report figures with complete lineage | 100% (the validator blocks a report that has a reported figure without a citation, or a derived figure without a calculation record) | Not measured |
| Share of comparisons with an explicit methodology | 100% (each one carries an engine verdict, a rule-set version, and allowed and prohibited uses) | Not measured |
| Report reproducibility | 100% of 50+ calculations re-run from stored inputs in tests; stale reports are flagged when data changes | Not measured |
| Unsupported outputs prevented | Claim audit: 6 incorrect, 2 misleading and 1 incomparable claim found among 11 from FoodIQ's own pre-audit report. Assistant validator: fabricated figures and pages rejected in tests | Not measured |

No productivity improvement is claimed until a manual baseline exists.

## 2. Architecture (Productisation 2.1)

```
Browser (vanilla JS: app.js + research.js, claims.js, reports.js, auth.js)
   │  same-origin HTTPS, HttpOnly session cookie, X-FoodIQ-CSRF on writes
   ▼
Caddy (TLS, HSTS) ──► FastAPI (uvicorn)
                        ├─ SecurityMiddleware: authentication, role policy, CSRF, request IDs, security headers, access log
                        ├─ /api/v1 routers (110 routes; 19 accept writes, all role-checked)
                        ├─ Services
                        │   ├─ registry/services.py   metric contracts, derived formulas, lineage, comparability engine,
                        │   │                         structural breaks, historical series/variance, commitments  ← AUTHORITATIVE
                        │   ├─ claims/engine.py, store.py      claim checks, review workflow
                        │   ├─ research_reports/*      builders → validator → versioned store → HTML/PDF/CSV
                        │   ├─ assistant/*             optional AI (off), read-only tools, output validator
                        │   ├─ security/*              accounts, sessions, roles, audit, start-up checks
                        │   └─ analytics/* (legacy)    pandas layer for the older dashboards (see §4)
                        └─ SQLite (single file, WAL)  +  source archive (14 PDFs, read-only)  +  data/reports (rendered reports)
```

| Area | Implementation |
|---|---|
| **Frontend** | Static HTML, CSS and JS served by FastAPI. No build step. The browser computes no financial figure: all numbers come from the API. Workspaces: Overview, Company, Competitive, Unit Economics, Quantitative, Metric Registry, Comparability Workbench, Definition Drift, Historical Analysis, Published Claim Audit, Management Commitments, Evidence Explorer, Research Reports |
| **Backend** | FastAPI 0.115+, SQLAlchemy 2, Alembic. Synchronous handlers, one SQLite connection per operation |
| **Database** | SQLite. Schema changes only through Alembic. The revision chain runs from `35e4bafc2e8f` to `p21a`, and every data migration can be downgraded (each was tested upgrade → downgrade → upgrade on a copy). SQLite fits the measured load: single-digit concurrent users and a 4 MB database. PostgreSQL is deferred until there are several concurrent writers or more than one app instance |
| **Authentication and authorisation** | Local accounts (`security/auth.py`), scrypt hashes, server-side sessions, roles viewer < analyst < reviewer < admin, path-based write policy (`security/middleware.py`) |
| **Files and PDFs** | Source PDFs are resolved by SHA-256 from the read-only archive and served only to signed-in users at a physical page. Uploads go to `data/uploads/<disclosure-id>.pdf`; the client file name is never used. Rendered reports are stored in `data/reports/research` |
| **Calculations** | Registry services and derived contracts are the single authority. The claim engine, report builders and assistant all call them. See §4 for the legacy layer |
| **AI** | Optional and off by default. It calls read-only tools only, and every answer goes through the output validator. See `docs/PHASE20_AI_VALIDATION_2026-12-01.md` |
| **Reports** | Deterministic builders, then a 12-rule validator, then a versioned record with a data fingerprint, then the renderers. HTML is the source; PDF is printed by headless Chromium (bundled in the image) |
| **Background jobs** | None. The slowest operation (report PDF, about 1.6 s) runs within the request. A queue is not justified at this load |
| **Deployment** | Docker image plus Compose with Caddy for HTTPS. The database, reports, backups and archive are host volumes. See `docs/OPERATIONS.md` |
| **Monitoring and logging** | Structured access log (request ID, path, status, user, duration; no cookies, bodies or query strings). `/api/v1/health` for liveness, `/api/v1/health/ready` for readiness, a container HEALTHCHECK, and the audit log for material actions |

### Database relationships

`source_documents` 1–n `source_pages` 1–n `metric_observations`. Each observation is also linked to:

- `metric_definitions` (raw);
- `metric_contracts`, through `observation_metric_id` and segment, with 1–n `metric_contract_versions`.

These tables reference pages:

- `structural_breaks.evidence_page_id`
- `commitments.source_page_id` and `commitments.actual_source_page_id`
- `data_quality_flags.observation_id`, which holds the correction audit trail

The remaining tables:

- `source_conflicts` (with resolution);
- `comparability_rules` and `comparability_evaluations` (the evaluation log);
- `published_claims` 1–n `claim_reviews` (append-only by design);
- `research_reports`, versioned by `family_id`;
- `users` 1–n `sessions`;
- `audit_events`, append-only through database triggers.

## 3. API engineering (Productisation 2.3)

- **Inputs** are validated by Pydantic models with length limits and enumerated values. Quarter parameters are checked against the quarters in the database.
- **Responses** are `{"status": "success", "data": …}` for the research routers. Some legacy routers return their historical shapes, which are kept for compatibility.
- **Errors**: 401 when signed out, 403 for the wrong role or a missing CSRF header, 404 for an unknown ID, 422 for invalid input, 503 for a disabled feature (AI) or no PDF browser, and 410 for retired forecasting routes. Unhandled exceptions return a generic 500 with a request ID; the stack trace is logged, not returned.
- **Limits**: list endpoints are capped (for example claims 200, audit log 1,000, reports 200) and searches are length-limited. No rate limiter is used beyond the login lockout, because there are no anonymous endpoints except health and login.
- **No internal paths, secrets or credentials** appear in responses. A test checks the document list.
- **API docs** (`/docs`) are available in development and hidden in production.

## 4. Single authoritative implementation: audit result

| Calculation | Authority | Other implementations found | Action |
|---|---|---|---|
| Margins on NOV (Eternal), take rate | `registry/services.derived_value` (DERIVED contracts) | `analytics/repository.py` built them separately and **switched basis silently** (GOV when NOV was missing; Swiggy QC moved to NOV in Q1FY27 once two NOV quarters became reported) | Aligned on 2026-12-02: one basis per company (Eternal NOV, Swiggy GOV) and no Blinkit take rate after the 1P switch. Tests enforce both |
| Period change, break rule | `registry/services.historical_variance` | `research_reports/builders._variance_status` | The builder applies the same rule to the cached series (a performance change); tests check the 1P break is respected |
| Comparability | `registry/services.evaluate_comparison` | `analytics/comparability_engine.py` (legacy L1–L4 levels used by the Competitive tab) | Both use the reviewed rule set. The legacy L-levels are documented in the Phase 12–17 register. Retiring them by moving the Competitive tab onto the registry engine is open work |
| Commitments | `registry/services.commitments_summary` | Legacy `credibility_engine.py` (pre-Phase 17 tracker) | Overview, reports and the Commitments tab use the registry. The legacy endpoints remain for compatibility |
| Reports | `research_reports/*` | Legacy `analytics/report_engine.py` (`/api/v1/reports`) | The UI uses the new engine only. The legacy API is kept, unlinked, and documented as superseded |

The legacy analytics layer (`analytics/*`, materialised `metrics` and `competitive_gaps` tables) still feeds the older dashboard tabs. It is rebuilt on every data build, so it can no longer go stale. Moving those tabs onto registry services is the main maintenance item.

## 5. Configuration and secrets (Productisation 2.4)

- **Settings** come from environment variables only. `.env.example` lists them with placeholders, and `.env` is git-ignored.
- **No secret exists in the repository.** Test credentials are generated per run inside the test copy of the database.
- **Start-up checks** (`security/startup.py`): in production FoodIQ refuses to start unless all of these hold:
  - the schema is at migration head;
  - an active administrator exists;
  - secure cookies are on;
  - API docs are off.
  - A missing source archive is reported.
- **The first administrator** is created with `python -m backend.app.security.cli create-admin`. The password comes from an environment variable or a prompt, never a command-line argument.

## 6. Dependencies and code quality (Productisation 2.5)

- **Runtime** (`requirements.txt`): fastapi, uvicorn, pydantic, sqlalchemy, alembic, pandas, numpy, scipy, python-multipart, python-dotenv, httpx, requests.
- **Optional:** `anthropic`, in `requirements-ai.txt`.
- **No vulnerability scanner** (pip-audit) is installed in this environment, so no claim about known vulnerabilities is made. The CI workflow runs `pip-audit` on every build.
- **Retired forecasting code** stays archived and is not imported; a test enforces this.
- **Removed while auditing:** the CORS wildcard with credentials, a fake notification badge, a hard-coded "KA" avatar, and the client-supplied upload path.
