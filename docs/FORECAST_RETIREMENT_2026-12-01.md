# Retirement of forecasting and scenario functionality — 1 Dec 2026

Scope decision by RUT: FoodIQ covers historical, reported, independently verifiable information only.
This record lists what was retired, what was preserved, what changed and what is still unsupported.
All results below come from actual runs on 1 Dec 2026. Nothing has been pushed to GitHub.

## 1. Retired modules, routes and UI components

| Kind | Item | Now |
|---|---|---|
| Module | `backend/app/analytics/scenario_lab.py` (multi-quarter simulation, sensitivity grid, break-even, Monte Carlo, saved scenarios) | deleted from the app; archived |
| Module | `backend/app/analytics/scenario_model.py` (gap-closing model, quarters to parity, elasticity tiers) | deleted; archived |
| Router | `backend/app/api/v1/scenarios.py` | deleted; archived |
| Routes | `POST /scenarios/run`, `GET /scenarios/sensitivity`, `/breakeven`, `/monte-carlo`, `POST /scenarios/save`, `GET /scenarios/saved`, `/saved/{id}` | HTTP 410 Gone (`api/v1/retired.py`), hidden from `/docs` |
| Route | `GET /analytics/scenario-model` | HTTP 410 Gone, hidden from `/docs` |
| Report type | `SCENARIOS_AND_SENSITIVITY` | removed (8 report types remain) |
| Report section | `scenario_analysis` (₹813.20 break-even, hard-coded "FY28 Instamart CM −1.8% to +0.4%" interval) | removed from all report types |
| Report text | Cover line "multi-segment scenario simulation"; executive summary with a causal claim ("store vintage … dominant drivers of break-even") and a wrong starting AOV (₹498 vs reported ₹487) | replaced by text computed from stored observations |
| Exporter | `06_scenario_model.csv`, `06_scenario_sensitivity_matrix.csv`, `scenario_extended.csv` generation | removed; CSVs untracked and archived |
| UI | Sidebar "Scenario Lab" entry; `tab-scenarios` workspace (AOV / stores / take-rate sliders, simulated CM, quarters to parity); overview "Scenario Lab" card; "Save Scenario" modal; slider CSS | removed |
| JS | `renderScenarios`, `runScenarioSimulation` (hard-coded −1.0% / 4.3% base, 8 bps/₹), `confirmSaveScenario` (claimed "committed to database" but did not persist), `savedScenarios` state | removed |

Not replaced by anything forward-looking.

## 2. Archival inventory (what was preserved)

* Git tag `archive/pre-forecast-retirement-20261201` (local) on commit `8f8daa4`: full pre-retirement code.
* `archive/retired_forecasting_20261201/` (local, gitignored, never imported by the app):
  * `code/` — pre-retirement copies of the 3 retired modules, 10 edited app files (backend + frontend), the 5 edited test files and the 3 scenario CSVs (statistical_research.py only had a comment changed; its prior version is in git).
  * `data/foodiq_pre_retirement.db` — byte copy of the database before any change (SHA-256 starts `3a404854b5ea`).
  * `data/saved_scenarios_full_export.json` (54 rows) and `data/generated_reports_full_export.json` (124 rows, original text).
  * `report_exports/` — 91 previously generated HTML/PDF/DOCX/CSV report exports that contained scenario content, moved out of `data/reports/exports*/` byte-verified.

## 3. Historical capabilities retained

Decomposition, margin bridges, unit economics, network/store productivity (historical throughput), competitive gaps
and comparability rules, structural-break register, historical relationship studies (Pearson/Spearman, CIs, p-values,
BH-FDR, first differences), lead-lag association (relabelled as historical; finding now computed from the actual p-value),
commitment tracker, source lineage, report generation (8 types) and exports.

Also corrected because they broke the data-integrity rules:

* **Overview dashboard** (`overview_service.py` rewritten). The old version returned hard-coded KPIs, chart series, segment
  tables and scatter points on every request (its "Total" lookup never matched). It showed an invented **Blinkit CM of 4.3%**
  (the 4.3% in the Eternal Q2 FY27 letter is food-delivery Adj. EBITDA as % of GOV), invented Blinkit AOV/CM scatter
  points and R² 0.884, and labelled REL-001 "p < 0.01" (actual p = 0.097). All values are now read from the database;
  missing values are shown as "Not disclosed" / "Not in database"; NOV and GOV are labelled and never added together.
* **Quant Research tab**: fixed field names so the table renders, with "FDR q < 0.05" / "Not significant" labels.
* **Revenue trend chart**: removed the fixed 6,000 axis maximum that was sized to the fake series.

## 4. Before / after tests

Run on a disposable copy of the repo (the suite writes to `data/foodiq.db`).

| | Before | After |
|---|---|---|
| Result | 145 passed | **170 passed**, 0 failed |
| Removed (tested retired code) | — | 13: `test_scenario_model_monotonicity`, `_multi_tier_matrix`, `_segment_isolation`, `test_api_analytics_scenario_model`, `test_scenario_simulation_quick_commerce_empirical_pedigree`, `test_strict_cross_segment_elasticity_isolation`, `test_two_variable_sensitivity_matrix`, `test_breakeven_analysis_calculation`, `test_monte_carlo_bounded_simulation`, `test_persistent_scenario_storage`, `test_api_quantitative_and_scenario_endpoints` (renamed, scenario part replaced by a 410 check), `test_e2e_workflow_d_scenario_analysis`, `test_workflow_d_scenario_modelling` |
| Replaced | — | 3: `test_api_quantitative_endpoints`, `test_e2e_workflow_d_scenario_endpoints_retired`, `test_workflow_d_scenario_modelling_retired` |
| Updated | — | `test_phase7`: 8 report types; `scenario_analysis` must be absent. `test_phase6`: `tab-scenarios` removed from expected panes |
| New | — | 35 in `test_forecast_retirement.py`: 410 for all 8 retired routes; absent from OpenAPI; modules gone and not imported; no forecasting UI/JS; reports free of ₹813/₹826/FY28/Monte Carlo/parity text; Blinkit CM/AOV stay NULL and show as unavailable; overview values equal same-company observations; every `metrics` value traces to the same company's observations; GOV/NOV never substituted (Swiggy food NOV stays NULL); CM basis = % of GOV; take-rate basis recorded and reproducible; REL-001 regression reproduces from DB (N = 10, r, R², p); insignificant results labelled; 13 historical endpoints + lineage still work |

Removed tests are preserved in `archive/retired_forecasting_20261201/code/backend/tests/`.

## 5. Database changes

Backup taken first (`archive/retired_forecasting_20261201/data/foodiq_pre_retirement.db`). `PRAGMA integrity_check` = ok after.

1. `metrics` (derived table, rebuilt by `build_and_materialize_analytical_tables`): 3 new columns
   `take_rate_basis`, `contribution_margin_basis`, `adj_ebitda_margin_basis`. Verified: same 120 rows, all existing columns identical.
   `guidance_log` and `competitive_gaps` rebuilt: identical.
2. `generated_reports`: in 49 stored reports the `scenario_analysis` section was replaced by a "[Retired section]" notice;
   in all 124 the cover phrase "econometric validation, and multi-segment scenario simulation" was replaced by
   "and historical statistical analysis". Originals are in the JSON export.
3. `saved_scenarios` (54 rows): **not dropped**. Only the retired code used it; contents exported. Dropping it needs your approval.
4. No change to `metric_observations`, `source_documents`, `source_pages` or any other canonical record.

## 6. Regression report (approved workflows)

* App starts with the standard command; `scripts/verify_workflows.py`: ALL WORKFLOWS 1–9 PASS.
* Retired routes return 410; OpenAPI lists 67 paths, none containing "scenario".
* Browser check (built-in browser, hard reload): sidebar has no Scenario Lab; Overview, Financial Analysis, Unit Economics,
  Competitive, Quantitative Research (10 studies), Management Tracker, Evidence Explorer, Report Studio and Research
  Library all render with **no console errors**. `data/foodiq.db` unchanged by browsing.

## 7. Remaining unsupported analytical claims (not fixed in this task)

1. **Eternal canonical values disagree with the shareholder letters** (they come from the hard-coded
   `COMPARATIVE_GROUND_TRUTH` in `ocr_validator.py`). Spot checks against the extracted letter text:
   * Q2 FY27 food Adj. EBITDA: DB ₹666 Cr vs letter ₹627 Cr (₹666 Cr is the *consolidated* figure).
   * Q2 FY27 Blinkit Adj. EBITDA: DB ₹13 Cr vs letter ₹184 Cr. Q1 FY27: DB −₹102 Cr vs letter **+₹102 Cr** (sign flipped).
   * Q2 FY27 going-out Adj. EBITDA: DB −₹36 Cr vs letter −₹64 Cr. Hyperpure: DB ₹18 Cr vs ₹10 Cr (Q1 FY27 ₹17 vs ₹6).
   * Blinkit stores: DB 2,700 / 2,410 vs letter 2,751 / 2,443 (Q2 / Q1 FY27).
   These now surface on the dashboard segment table because it reads the database. Correcting canonical records needs
   your approval (plan step 4: re-extract Eternal values from the PDFs).
2. Report narratives still hard-coded in `report_engine.py`: competitive section ("242 bps" spread, tier wording) and the
   key-findings / research-workbench verdict text in `competitive_findings.py` and `statistical_research.py`.
3. Comparability rule `RULE-PROFITABILITY-MARGINS` pairs Swiggy CM % with Eternal food Adj. EBITDA (₹ Cr) as "ADJUSTED" (plan step 2).
4. `repository.py` picks the first non-empty metric with `or`, so a reported value of exactly 0 would be skipped; Swiggy
   adjusted revenue falls back to `swiggy_revenue_cr` (reported revenue, a different measure).
5. Take rate uses NOV where reported and GOV otherwise, so Swiggy food (GOV) and Swiggy QC (NOV) take rates are on
   different bases. The basis is now recorded, but the comparison screens do not show it yet.
6. Sidebar "Data Status" numbers and "Last Updated 09 Nov 2026" are static HTML (currently accurate except the date).
7. Swiggy consolidated adjusted revenue is not ingested, so the dashboard shows "Not in database" for it.
