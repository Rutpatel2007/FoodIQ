# FoodIQ — architecture and feature inventory (verified 1 Dec 2026)

Written from the code and database, not from earlier reports. Where the README disagrees with the
code, that is called out under "Documentation drift".

## What it is

A local research workstation comparing **Eternal Ltd** (Zomato food delivery, Blinkit quick commerce,
District/going-out, Hyperpure) and **Swiggy Ltd** (food delivery, Instamart) from their quarterly
shareholder letters, Q1 FY25 – Q2 FY27 (10 quarters). Audience: equity research / strategy analysts.
Core principle: never fabricate undisclosed values (stored as NULL) and block comparisons of metrics
with different denominators.

## Runtime

* Start: `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload` (`run_foodiq.bat` / `.sh`).
  If `data/foodiq.db` is missing, the launcher first runs `python -m backend.app.ingestion.runner`.
* UI at `/` (served from `frontend/` under `/static`), Swagger at `/docs`.
* Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, pandas, numpy, scipy. Chart.js 4 vendored in `frontend/vendor/`.
  PyMuPDF is **not** a dependency and is not imported.

## Layout

```
backend/app/
  main.py            FastAPI app, 17 routers under /api/v1, static mount
  config.py          paths; DB = data/foodiq.db (env DATABASE_URL overrides);
                     source packs = archive/FoodIQ_{Eternal,Swiggy}_Compact (fallback: repo root)
  database.py        engine, SessionLocal, FK pragma
  models/            ORM: core, metrics, governance, management
  schemas/           Pydantic contracts
  ingestion/         runner.py, swiggy_ingest.py, eternal_ingest.py, ocr_validator.py
  analytics/         21 engines + repository.py (pandas access layer, raw sqlite3)
  services/          governance_service (comparability rules), lineage_service
  api/v1/            17 route modules, 73 endpoints
backend/alembic/     single initial migration (35e4bafc2e8f)
backend/tests/       19 modules, 145 tests (conftest + per-phase suites)
frontend/            index.html, app.js (single FoodIQApp class), style.css, vendor/chart.min.js
data/foodiq.db       primary DB (tracked in git)
data/processed/      13 analytical CSV snapshots
data/reports/        audit/lineage/quality reports; exports/ (gitignored)
data/backups/        two older DB snapshots (tracked)
scripts/             backup_db, restore_db, verify_workflows (needs server running), test_browser_rendering
archive/             gitignored, local only — see below
docs/                API, ARCHITECTURE, DATA_AND_METHODOLOGY, DEVELOPMENT, this file, consolidation record
```

## Data pipeline

1. **Sources** (local only, `archive/`): 14 PDFs — 6 Swiggy shareholder letters (Q1 FY26–Q2 FY27),
   7 Eternal letters + 1 Eternal company overview (Apr 2025). All 14 PDF SHA-256s match
   `source_documents.file_checksum_sha256`.
2. **Swiggy**: `swiggy_ingest.py` loads the pre-extracted research pack CSVs
   (`FoodIQ_Swiggy_Research_Pack/data/{raw,curated,quality}`, `sources/source_page_index.csv`) — 400 observations.
3. **Eternal**: `eternal_ingest.py` loads page text from `Extracted_text/page_by_page`, but the
   **financial values come from a hard-coded table `EternalOCRValidator.COMPARATIVE_GROUND_TRUTH`**
   in `ocr_validator.py`; the "OCR reconciliation" step replays simulated corrupted tokens against it
   (e.g. `"g281"` for Q2 FY25 food NOV). Dark-store counts, events and initiatives are also hard-coded lists. 170 observations.
4. `runner.py` writes run logs and regenerates `data/reports/*` (ingestion summary, quality, lineage, unresolved).

## Database (24 tables, current row counts)

companies 2 · business_segments 14 · source_documents 14 · source_pages 509 (285 with text) ·
metric_definitions 85 · metrics 120 · metric_observations 570 (568 PASSED, 2 RESTATED, 0 NULL values) ·
derived_metrics 0 · comparability_rules 6 · data_quality_flags 22 · source_conflicts 9 · corporate_events 4 ·
competitive_gaps 130 · management_guidance 18 · guidance_log 18 · guidance_outcomes 18 ·
management_commentary 90 · strategic_initiatives 30 · disclosure_register 71 · ingestion_runs 30 ·
ingestion_action_log 128 · generated_reports 124 · saved_scenarios 54 · alembic_version 1.
Provenance chain: observation → `source_page_id` (all 570 set) → `source_pages` → `source_documents` → PDF.

## Features (UI tab → API → engine)

| UI | Main endpoints | Engine(s) |
|---|---|---|
| Overview (KPI cards, revenue trend, takeaways) | `/analytics/overview-summary`, `/analytics/company-overview` | overview_service |
| Financial analysis: decomposition, margin bridge, leverage | `/analytics/decomposition`, `/analytics/margin-bridge` | decomposition, margin_bridge, metric_reconciliation |
| Unit economics, dark stores, throughput | `/analytics/unit-economics`, `/analytics/network-comparison` | unit_economics, network_productivity |
| Competitive benchmarking | `/competitive/gaps` (+ comparability, metric-matrix, events, structural-breaks, findings) | competitive_gaps, competitive_findings, competitive_attribution, structural_breaks, comparability_engine |
| Quantitative research | `/quantitative/relationships` (+ growth-trends, workbench) | statistical_research (Pearson/Spearman/OLS, first differences, lag-1, BH-FDR), leading_indicator |
| Scenario lab | `/analytics/scenario-model` (+ `/scenarios/*`: run, sensitivity, breakeven, monte-carlo, save) | scenario_model, scenario_lab (Monte Carlo, default 1,000 iterations, seed 42) |
| Management tracker | `/credibility/commitments` (+ statements, scorecard, narratives, initiatives) | credibility_engine, guidance_scorer |
| Evidence explorer | `/documents`, `/observations/{id}/lineage` | lineage_service |
| Report studio | `POST /reports/generate`, `/reports/{id}/export/{html,pdf,docx,csv}` | report_engine, exporter |
| (API only) Disclosure monitor | `/disclosures/*` upload/approve/rollback/anomalies | disclosure_intelligence |
| (API only) Extensions | `/extensions/*` | extension_framework |

## Local-only material in `archive/` (not on GitHub)

* `FoodIQ_Eternal_Compact/` — 8 PDFs, 293 extracted-text files (full + page-by-page), 7 annexure OCR files, source register. **Runtime dependency.**
* `FoodIQ_Swiggy_Compact/` — 6 PDFs, research pack (curated/raw/quality CSVs, page text, docs, analytical
  hypotheses, extraction prompt, full project specification .docx). **Runtime dependency.**
* `docs/` (89 earlier docs incl. v1.1), `reports/` (83 phase audit reports), `scripts/` (43 audit/generator scripts),
  `scratch/` (28 exploratory scripts), `src/` (10 early prototype modules), `cleanup_audit/repository_inventory.csv`.
* `pre_cleanup_backup_snapshot/` — 15 older-version files merged on 1 Dec 2026 (see CONSOLIDATION_2026-12-01.md).

## Documentation drift (README vs code)

* README tree lists `app/core/`, `app/db/`, `frontend/{assets,css,js}/` — none exist.
* "Tailwind CSS", "PyMuPDF vector extraction", "bounding-box coordinates (x0,y0,x1,y1)" — not in the code or schema.
* "10,000-run Monte Carlo" — default is 1,000. "12 relationship studies" — API returns 10.
* Clone URL `github.com/rutpatel/FoodIQ` — actual is `github.com/Rutpatel2007/FoodIQ`.
