# Phase 19: Research and Decision Reports

Date: 2026-12-01 · Schema `p19a_research_reports` · Calculation version `FIQ-CALC-2026.12.01` · Template `FIQ-RPT-TPL-2026.12.01`

**Gate: PASS.** The seven approved report types generate end to end from backend data, and each one passes the 12-rule validator before it is marked VERIFIED. Each stored report also has:

- versions;
- a fingerprint of the data it used;
- citations that resolve to physical PDF pages;
- calculations that can be reproduced from their recorded inputs;
- HTML, PDF and CSV exports.

No AI writes report text. The optional AI layer belongs to Phase 20 and is not connected to reports.

## How a report is made

1. The user chooses a report type and parameters in **Research Reports**, plus their name.
2. The backend checks the parameters:
   - the quarter must exist in the database;
   - the segment must suit the report type;
   - the company must be Eternal or Swiggy.
3. A builder (`backend/app/research_reports/builders.py`) reads data only through the metric registry:
   - contracts;
   - observations and series;
   - derived formulas;
   - the comparability engine;
   - structural breaks;
   - the commitment and claim registers.
4. Every figure becomes a labelled cell or statement. The labels are:
   - **Reported** (with a citation)
   - **Derived** (with a calculation record)
   - **Management explanation** (quoted, or marked as a paraphrase, with its page)
   - **Analyst interpretation**
   - **Unverified**
   - **Unavailable**
   - **Comparability limitation**
   - **Definition**
   - **Database count**
5. Every calculation records:
   - its ID and formula;
   - named inputs, each with observation ID, contract, period, unit and source page;
   - the transformation steps and the rounding rule;
   - the calculation version and the output.
6. Citations resolve to the source document, company, period, physical PDF page and the observations or quoted excerpt behind them.
7. The validator runs before anything is stored. If any critical check fails, the report is stored as FAILED_VALIDATION and never shown as verified. It checks that:
   - every referenced contract exists;
   - every observation exists and matches the database;
   - every calculation re-runs to the same output;
   - every citation resolves to a real page;
   - every quoted excerpt is on its page;
   - no citation or calculation reference is left dangling;
   - every comparison has an approved verdict, with no gap shown where none is permitted;
   - no change is calculated across a high-materiality break;
   - missing and unverified values are never shown as numbers;
   - no numerical statement lacks a citation or calculation;
   - every causal statement is attributed to management or labelled as interpretation;
   - there is no forecasting language outside quoted management statements.
8. The report is stored with:
   - its version (same type and parameters form one family, and each new run supersedes the previous one);
   - the actor and timestamp;
   - its parameters;
   - the rule-set, calculation and template versions;
   - the validation result;
   - a SHA-256 fingerprint of every observation it used.
9. When a stored report is opened, the fingerprint is recomputed. If any of those observations has changed, the report is marked **source data changed since generation**, and **Re-validate** shows which checks now fail. An old report never appears to reflect new data.

## The seven report types

| Report | Parameters | What it contains |
|---|---|---|
| Company financial performance | company, quarter, optional segment | One table per segment: year-ago, prior-quarter and current value, QoQ and YoY change. Margins on NOV for Eternal. Management explanations. Structural breaks for the period. Limitations |
| Cross-company comparability | segment type, quarter | Definitions with source pages. Every like-for-like pair evaluated by the comparability engine. A gap only where permitted. Blocked comparisons with reasons. Directional observations. Each company's own YoY change, side by side and not ranked |
| Historical unit economics | company, segment, quarter range | Numerators and denominators of each measure. Reported and derived per-order and per-store values by quarter. Break limitations |
| Profitability and variance | segment, from and to quarter | Revenue, margin base, Adjusted EBITDA and margin by quarter. Exact decomposition of the EBITDA change into scale, margin and interaction effects. Management explanations (unquantified) |
| Management commitments | company | Status counts with the evaluable denominator. Each commitment's verbatim statement (located on its page), deadline, actual result and method |
| Published claim audit | one or more claims | Claim wording, source, verdict (marked PROPOSED until reviewed), each check with its evidence, any correction, and reviewer decisions |
| Evidence and data quality | none | Coverage. Observations by type. Corrections. Missing quarters by contract. Source conflicts and resolutions. Incomplete definitions. Break-candidate review counts. Lineage gaps |

The legacy "Institutional Report Studio" UI has been replaced by this workspace. Its `/api/v1/reports` endpoints are kept for compatibility but are no longer linked from the interface. Their narrative templates predate Phase 11, and the Phase 18 claim audit found 6 incorrect claims among the 11 it checked from one of those reports.

## Rendering

- **HTML and PDF** share one print-ready template:
  - A4 pages, numbered "Page n of N", with the report ID and version in the footer;
  - a metadata block (versions, data snapshot, validation status);
  - a label legend and the methodology;
  - the sections;
  - a calculation appendix, a source table and the validation table.
- **PDF** is printed by headless Chrome or Edge with browser headers removed. If no browser is installed the endpoint returns 503, and the HTML export remains available. On a server, set `FOODIQ_PDF_BROWSER` to point at Chromium.
- **CSV** contains every table, a column with each value's class and references, the calculation list and the source list.

## Verification

- **Tests:** `backend/tests/test_phase19_research_reports.py`, 8 tests. Full suite: 286 passed. They cover:
  - all seven types generate VERIFIED;
  - every citation resolves to a physical page and every reported cell is cited;
  - more than 50 calculations re-run from their stored inputs;
  - blocked and directional comparisons show no gap;
  - the Blinkit revenue change across the 1P break is not calculated;
  - the validator catches a tampered output, forecasting language, an unattributed causal statement, a missing value shown as 0 and an unresolved citation;
  - versioning, and stale-data detection after an observation changes (re-validation then fails, and passes again once restored);
  - API errors and the HTML, CSV and PDF exports.
- **Browser** (built-in):
  - Generated a cross-company food report for Q1FY26 and a two-claim audit report from the workspace. Both VERIFIED, both previewed in the page, and the PDF opened (200, application/pdf).
  - Data Quality with no parameters works.
  - A missing name was rejected.
  - No console errors apart from that deliberate rejection.
- **PDF reviewed visually:** clean tables, labels and references, and page numbers in the footer.

## Defect found and fixed in the comparability engine

While building the cross-company report I found that **GOV against NOV** was blocked only for food delivery, where a reviewed rule exists. For quick commerce, out-of-home and B2C it came out as DIRECTIONAL. A new dimension, "1b Order value measure", now blocks GOV against NOV for every segment, because GOV is gross of discounts and NOV is net of them. All 286 tests pass and the claim register was re-evaluated; no proposed verdict changed.

## Limitations

- Management explanations for Swiggy come from the research pack's paraphrases, labelled as such and cited. For Eternal, only explanations quoted in the claim register are included. Neither is verified beyond being located on the page.
- The profitability decomposition is arithmetic. The disclosures do not quantify the causes, so the effects cannot be attributed to them.
- PDF output needs a Chromium-family browser on the host (Milestone 7 packages one).
- Reports carry the actor's typed name until authentication is added (Milestone 6).
