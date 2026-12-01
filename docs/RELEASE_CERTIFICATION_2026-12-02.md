# FoodIQ 2.0.0-rc1: Release Certification and Launch Decision

Date: 2026-12-02 · Schema `p21a_users_sessions_audit`

## Decision: B. INTERNAL RESEARCH READY

FoodIQ is ready for use by its own development and research team, on a machine the team controls. It is **not yet ready for external customers**, including a controlled pilot. The data, calculations and reports are sound. What is missing is outside the code:

1. **The production container has not been built or run, and HTTPS has not been exercised.** Docker Desktop's engine did not start on this machine. The same code passed a production-like run from a clean export of the repository, but the image itself is untested.
2. **Rights to the source PDFs have not been reviewed.** FoodIQ serves the companies' shareholder letters to signed-in users. Before anyone outside the team uses it, that redistribution, the research disclaimer, terms of use and a privacy notice need a legal check. No such review has been done.
3. **No intended user has tried FoodIQ, and no human has reviewed its verdicts.**
   - The workflow was validated by the engineering session, not by an independent analyst.
   - All 31 claim verdicts are still engine proposals.
   - The AI benchmark gold answers lack analyst sign-off.
   - There is no evidence yet of customer demand, adoption or product-market fit.
4. **Known-vulnerability scanning has not run.** pip-audit is configured in CI but was not available here.

### To reach C. Controlled Pilot Ready

1. Build and run the Docker image with Caddy on a host with a real domain. Verify HTTPS, secure cookies and the start-up checks.
2. Run `pip-audit` and fix anything it finds.
3. Get a legal review of PDF serving and research use. Add terms, a disclaimer and a privacy notice.
4. Have a named reviewer finalise the 31 sample claims and sign off the benchmark gold answers.
5. Run 3 to 5 sessions with intended users on the primary workflow, and record the manual baselines in `docs/PRODUCT_ARCHITECTURE.md` §1.
6. Configure the log alerts in `docs/OPERATIONS.md`.

## Gates

| Workstream | Result | Basis |
|---|---|---|
| Milestone 1: audit of Phases 11–17 | PASS (data integrity) | Every Swiggy value confirmed or excluded; break candidates reviewed; conflicts resolved; a rebuild from scratch matches the live database. See `MILESTONE1_PRELAUNCH_AUDIT_2026-12-01.md` |
| Phase 18: published claim audit | CONDITIONAL PASS | Engine, register, review workflow and history work end to end. No verdict is finalised by a human reviewer yet |
| Phase 19: research and decision reports | PASS | All 7 types generate, are validated, versioned and reproducible, and cite PDF pages; PDF, HTML and CSV export work |
| Phase 20: AI validation benchmark | CONDITIONAL PASS (harness); AI **disabled** | Harness, validator and 36-item benchmark tested on a non-AI stand-in only. No real model has been run (no API key, by RUT's decision) |
| Product security | CONDITIONAL PASS | 14 tests cover accounts, roles, lockout, CSRF, the append-only audit log, upload path traversal, SQL injection, XSS storage, headers and PDF id traversal; documented in `OPERATIONS.md`. Missing: an external penetration test, pip-audit, multi-factor authentication, password reset by email (administrators reset passwords) |
| Product reliability | CONDITIONAL PASS | Backup and a real restore test passed; health and readiness checks; generic error handling; failed AI and missing PDF browser degrade to 503s. Missing: alerting not configured; the container is untested |
| Product usability | CONDITIONAL PASS | The 11-step primary workflow was completed in the browser (below); onboarding guide and phone layout added. Missing: no independent new user has tried it |
| Product data integrity | PASS | No unresolved critical data or calculation defect. Defects found during this work were all fixed and tested (list below) |
| Product deployment | CONDITIONAL PASS | Production-like run from a clean export: built the database from the archive, start-up checks, sign-in, PDFs, a verified report and its PDF. Missing: Docker image build and HTTPS proxy not exercised |

The decision is not "Controlled Pilot" or higher because several gates are conditional and the conditions involve external parties: users, legal review and the deployment host. They cannot be closed in code.

## Test results

- **Automated suite: 308 passed, 0 failed.** It runs on a disposable copy of the database and covers:
  - unit and integration tests for every phase;
  - regression;
  - a full rebuild from scratch compared with the live database;
  - every migration upgrading and downgrading on copies;
  - API tests;
  - security tests;
  - retired-forecasting checks;
  - report validation, including negative cases.
- **Browser runs** in the built-in browser, against test copies of the database:
  - the Phase 18 review and override flow;
  - Phase 19 report generation and PDF;
  - sign-in for viewer and administrator, with role refusals;
  - the phone-width layout;
  - the production-like primary workflow below.
- **Performance** (`docs/evidence/perf_2026-12-02.json`, 10 runs each, test copy):

| Operation | Median |
|---|---|
| Executive overview | 149 ms |
| Registry search | 10 ms |
| Contract detail | 21 ms |
| Lineage | 8 ms |
| Source PDF (4.6 MB) | 36 ms |
| Historical series | 7 ms |
| Comparability evaluation | 20 ms |
| Claim list | 8 ms |
| Company-performance report | 333 ms (was 9.6 s before the series cache) |
| Data-quality report | 321 ms |
| Report PDF render | 1.6 s |

## Primary workflow validation (production-like instance, FOODIQ_ENV=production)

| Step | Result |
|---|---|
| 1. Open FoodIQ | Sign-in screen; no data reachable before sign-in |
| 2. Select a company | Company view switched to Swiggy |
| 3. Select a segment | Quick commerce |
| 4. Find a metric | "instamart gov" → SWIGGY.QC.GOV |
| 5. Understand its definition | Definition, unit and source page shown |
| 6. Inspect its source | **Issue found and fixed:** the Evidence Explorer opened on an unrelated default metric. Each quarter in a contract's observations now opens its own lineage (Q2FY27: 9,230, SWIGGY-Q2FY27 physical page 7, PDF opens). The document ID is now shown instead of an opaque file name |
| 7. Compare with another company | Swiggy food GOV vs Eternal food NOV, Q2FY27 |
| 8. Understand the verdict | BLOCKED, with reasons and allowed or prohibited interpretation |
| 9. Inspect history | SWIGGY.QC.GOV Q2FY26 → Q2FY27: +2,208 crore (31.44%), with both input pages |
| 10. Generate a report | Swiggy company performance Q2FY27: VERIFIED |
| 11. Reproduce a calculation | Appendix CALC-001: (341 − 292) / 292 × 100 with observation IDs; recomputes to the stated output |

A getting-started guide (dismissable) was added to the Overview after this run.

## Defects found and fixed during Milestones 1–9

**Data:**

- 9 Swiggy lineage or type corrections.
- 6 printed values that had never been captured.
- 16 Swiggy definitions cut off at 128 characters.
- Eternal NOV definitions resolved from the source.

**Calculations and comparability:**

- GOV vs NOV was compared directly outside food delivery.
- Blinkit "take rate" was shown after the 1P switch, in both the registry and the older dashboards.
- The older dashboards switched the denominator basis silently.
- Stale derived tables.
- A zero change produced 0 shares instead of none.
- The Overview showed Swiggy consolidated revenue as "not in database".

**Security:**

- **Disclosure upload let a client write files to any path.**
- The API was open without sign-in.
- CORS allowed any origin with credentials.

**Product:**

- Fake notification badge and hard-coded avatar.
- Phone layout unusable.
- Browser cached old JavaScript.
- Report generation took up to 38 s.
- Fresh database builds lost the correction audit trail.

## Production launch checklist (status)

| Item | Status |
|---|---|
| Environment variables validated | Done (start-up checks; `maintenance check`) |
| Secrets configured | Template only (`.env.example`); none in the repository |
| Database migration verified | Done (clean build and upgrade path, both tested) |
| Backups enabled | Script ready. Scheduling on the host is still to do |
| Recovery tested | Done (restore test passed 2026-12-02) |
| Authentication verified | Done (tests and browser) |
| Authorisation verified | Done (tests and browser) |
| PDF access verified | Done (signed-in only, checksum-resolved, physical page) |
| Reports verified | Done |
| Core workflows verified | Done by the engineering session; independent user still to do |
| Monitoring enabled | Health checks done; alerts still to configure on the host |
| HTTPS enabled | Configuration ready (Caddy); not exercised |
| Error handling verified | Done |
| No development-only routes exposed | Done (API docs hidden in production; retired routes return 410) |
| No fake financial values | Done (tests; the remaining UI fakes removed) |
| No forecasting endpoints restored | Done (tests and CI check) |

## Release notes

- **New:**
  - Published Claim Audit;
  - Research & Decision Reports (7 types);
  - optional AI assistant, disabled;
  - accounts, roles and audit log;
  - backup and restore tooling;
  - Docker and Compose deployment;
  - CI workflow;
  - operations and user guides.
- **Database:** migrations p18a, p18b, p18c, p19a, p20a and p21a. All are reversible and were tested upgrade → downgrade → upgrade. A backup was taken before each.
- **Rollback:**
  1. Restore the pre-upgrade backup in `archive/phase11_pre_correction_20261201/`.
  2. Check out commit `ca3b103` (Phase 11), `dd5cbb3` (Phases 12–17) or a later one.
  - Alternatively, run `alembic downgrade` to the matching revision.
- **Known limitations:** `docs/USER_GUIDE.md` "Known limitations" and the phase reports.
