# Folder consolidation record — 1 Dec 2026

Merges `FoodIQ_pre_cleanup_backup` into `FoodIQ`. Every file of both folders is listed, with
SHA-256 and the action taken, in [`consolidation_manifest_20261201.csv`](consolidation_manifest_20261201.csv).

## Safety backups (made before any change, verified)

Stored outside OneDrive at `C:\Users\Rut Patel\FoodIQ_backups\`:

| Archive | Files | Verification |
|---|---|---|
| `FoodIQ_full_incl_git_20261201.zip` | 990 (918 working files + 72 `.git` files) | every member re-read and SHA-256 matched; `testzip` clean |
| `FoodIQ_pre_cleanup_backup_full_20261201.zip` | 836 | every member re-read and SHA-256 matched; `testzip` clean |

Each zip has a `.sha256.json` sidecar listing the hash of every file.

## Findings

* `FoodIQ` (git repo, branch `main` = `origin/main` @ `8d9e868`, working tree clean) is the newer copy.
  The Nov-9 cleanup had already moved the backup's root folders (`FoodIQ_*_Compact`, `scratch`, `src`,
  `reports`, `docs/v1_1`, old `scripts`) into `FoodIQ/archive/`.
* `FoodIQ_pre_cleanup_backup` is **not** a git repo.
* Of its 836 files: 229 are byte-identical at the same path, 588 are byte-identical elsewhere in `FoodIQ`
  (mostly under `archive/`), and **19 had no identical copy** in `FoodIQ`.
* All 19 differing same-name files are **older** than the `FoodIQ` copy (mtimes 7–9 Nov vs 9–10 Nov).
* `data/foodiq.db`: the backup database is a strict subset of the current one — every row of every
  table in the backup exists identically in the current DB (checked with SQL `EXCEPT` per table; both
  pass `PRAGMA integrity_check`). The current DB has extra rows only in run/log tables
  (disclosure_register +24, generated_reports +54, ingestion_action_log +54, ingestion_runs +6, saved_scenarios +19).

## Actions taken

| Action | Count | Where |
|---|---|---|
| Retained in place (FoodIQ) | 918 | unchanged |
| Backup file already present, identical | 817 | not copied (duplicate); still in backup folder and zip |
| Unique backup file merged as older version | 15 | `archive/pre_cleanup_backup_snapshot/<original path>` |
| Excluded as regenerable | 4 `.pyc` | backup zip only |

The 15 merged files: `.coverage`, `README.md`, `backend/app/config.py`,
`backend/app/analytics/report_engine.py`, `backend/app/api/v1/analytics.py`, `backend/app/api/v1/reports.py`,
`data/foodiq.db` (2.6 MB, older DB), `data/reports/ingestion_summary.json`, four mock upload PDFs in
`data/uploads/` (80-byte test stubs written by the test suite), `frontend/app.js`, `frontend/index.html`,
`frontend/style.css` (pre-redesign UI).

**Nothing was deleted, overwritten or moved.** No application code was modified. The folder structure was
left as-is because `backend/app/config.py` resolves the source packs at `archive/FoodIQ_*_Compact`
(fallback: repo root); moving them to e.g. `sources/` would break ingestion.

## Pending owner decision

`FoodIQ_pre_cleanup_backup` is now fully redundant (every byte is either in `FoodIQ` or the verified zip).
It has **not** been deleted; deleting it needs RUT's approval.

## Not preserved elsewhere locally

Git history (local `.git` and GitHub) holds ~200 older blob versions (earlier DBs, reports, docs, the
Swiggy pack CSVs as committed before `d65119e`) that have no byte-identical working-tree copy — many differ
only in line endings (`core.autocrlf=true`). They remain recoverable via git and are included in the
`.git` copy inside the FoodIQ zip.
