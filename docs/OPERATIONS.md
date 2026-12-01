# FoodIQ Operations Guide

For administrators. Version 2.0.0-rc1.

## Environments

| Environment | `FOODIQ_ENV` | Database | Notes |
|---|---|---|---|
| Development | `development` | `data/foodiq.db` | API docs on; insecure cookies allowed over http://localhost |
| Test | `test` | A disposable copy, never the live file | `backend/tests/conftest.py` refuses to run when `FOODIQ_ENV=production`; tests create their own throwaway administrator |
| Production | `production` | Host volume `data/foodiq.db` | Refuses to start unless the conditions listed under Configuration hold |

Development and production use separate databases and separate accounts. No default or shared credential exists.

## Configuration

Copy `.env.example` to `.env` and fill it in. The variables are:

- `FOODIQ_ENV`
- `FOODIQ_COOKIE_SECURE`
- `FOODIQ_SESSION_HOURS`
- `FOODIQ_DOMAIN`
- `FOODIQ_DOCS_PUBLIC`
- `FOODIQ_LOG_LEVEL`
- `FOODIQ_CORS_ORIGINS`
- `FOODIQ_AI_ENABLED`
- `DATABASE_URL`
- `FOODIQ_PDF_BROWSER`
- `FOODIQ_BACKUP_DIR`
- `ANTHROPIC_API_KEY` (only if the optional assistant is used)

Check the configuration with:

```
python -m backend.app.maintenance check
```

In production FoodIQ refuses to start unless all of the following hold:

- the schema is at migration head;
- an active administrator exists;
- `FOODIQ_COOKIE_SECURE=true`;
- API docs are off.

## First deployment (Docker)

1. Put the source archive on the host at `archive/FoodIQ_Eternal_Compact` and `archive/FoodIQ_Swiggy_Compact`. It is not in git and never goes into the image.
2. Optionally place an existing `data/foodiq.db` on the host. Without one, the container builds the database from the archive on first start (about 1 minute).
3. Create `.env` from `.env.example` and set `FOODIQ_DOMAIN`. Caddy obtains the HTTPS certificate.
4. `docker compose up -d --build`
5. Create the first administrator:

   ```
   docker compose exec app python -m backend.app.security.cli create-admin --username <name> --name "<Full Name>"
   ```

   It prompts for the password: at least 12 characters, mixed case, and a digit.
6. Sign in at `https://<domain>`. Create the other accounts in the API: `POST /api/v1/admin/users`.

Without Docker, the equivalent is:

1. `pip install -r requirements.txt`
2. `python -m backend.app.maintenance bootstrap`
3. `python -m backend.app.maintenance upgrade`
4. `python -m backend.app.security.cli create-admin ...`
5. `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000` behind an HTTPS reverse proxy.

## Upgrades and rollback

- **Every release:**
  1. Back up the database (see below).
  2. Deploy the new image.
  3. The container runs `maintenance upgrade`, which applies migrations and rebuilds the derived tables.
  4. Check `/api/v1/health/ready`.
- **Rollback:**
  1. Stop the app.
  2. Restore the pre-upgrade backup.
  3. Deploy the previous image.
  - Alternatively, run `alembic downgrade <previous revision>` and redeploy the previous image. Every FoodIQ migration has a tested downgrade.

## Backups and recovery

| Item | Strategy | Frequency |
|---|---|---|
| Database | `python scripts/ops/backup.py backup`: an online SQLite backup with a JSON manifest (SHA-256, integrity, schema revision, row counts) | Daily, before every upgrade, and before any data correction |
| Source PDFs | Unchanging. `python scripts/ops/backup.py archive-manifest` records their SHA-256; keep one offline copy | When a document is added |
| Rendered reports | Regenerated on demand from the database (`data/reports/research`); back up with the database volume if PDFs must be kept | Weekly |

**Verification and restore test:**

1. `python scripts/ops/backup.py verify <file>` re-checks the checksum, integrity, schema revision and row counts.
2. `python scripts/ops/backup.py restore-test <file>` restores into a scratch file and runs the application's checks against it.

Run a restore test at least monthly. A backup that has never been restored is not verified.

The restore test performed on 2026-12-02 passed: integrity ok, row counts matched the manifest, schema `p21a`, 576 observations readable.

**Recovery targets:**

- Recovery point objective (RPO): 24 hours (daily backups). Use more frequent backups if research activity justifies it.
- Recovery time objective (RTO): 30 minutes:
  1. stop the app;
  2. copy the verified backup to `data/foodiq.db`;
  3. run `maintenance upgrade`;
  4. start the app.

## Accounts and roles

| Role | Can |
|---|---|
| viewer | Read every workspace, open evidence and stored reports |
| analyst | Everything a viewer can, plus enter claims, re-run checks, generate reports, run comparability evaluations, upload disclosures |
| reviewer | Everything an analyst can, plus approve or override claim verdicts (the final, published verdict) |
| admin | Everything, plus users, roles, password resets, the audit log, disclosure approval and rollback, extension registration |

- Five failed sign-ins lock an account for 15 minutes.
- An administrator cannot demote or disable their own account.
- Passwords are scrypt-hashed. Sessions are HttpOnly, Secure and SameSite=Strict cookies, and expire after `FOODIQ_SESSION_HOURS`.

## Audit log

`GET /api/v1/admin/audit` (administrators only) lists events newest first. Recorded events:

- sign-in, failed sign-in, lockout and sign-out;
- user creation, role and status changes, password resets;
- claim creation and review;
- report generation;
- disclosure upload, approval and rollback.

Data corrections are recorded in `data_quality_flags`, with before and after state, by the migrations that apply them. Database triggers make `audit_events` append-only.

## Monitoring

- **Liveness:** `GET /api/v1/health`. The container HEALTHCHECK polls it.
- **Readiness:** `GET /api/v1/health/ready` checks database integrity and key row counts.
- **Logs** go to stdout as `request_id=… method=… path=… status=… user=… ms=…`. They never include cookies, passwords, request bodies or query strings. Unhandled errors are logged with the request ID; the user sees only the ID.
- **Alerts to configure** on the log stream:
  - any 5xx;
  - more than 10 `LOGIN_FAILED` audit events in 10 minutes;
  - a failed readiness check;
  - `Report PDF` 503s (missing browser).

## Adding a new company disclosure (controlled workflow)

1. An analyst uploads the PDF (`POST /api/v1/disclosures/upload`). The checksum rejects duplicates; only PDFs are accepted.
2. Values are extracted into a register CSV under `data/source_evidence/`. Each row carries the raw extraction, the page and the evidence. New values are not published as verified.
3. A reviewer checks each value against the page (row-aware text check, or visual check for charts), as in `scripts/milestone1/swiggy_row_verify.py`.
4. A migration applies the register: it refuses if any row is not in its expected state, keeps the raw extraction, and writes audit flags.
5. Run the test suite, `backup.py backup` and `maintenance upgrade`. Check the Evidence and Data Quality report. The Data Status panel shows the latest correction and schema revision.

The latest ingested period and the latest verified period are reported separately in the Data Status panel and the data-quality report. FoodIQ never shows an invented freshness date.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| App exits at start in production | Read the log line "FoodIQ will not start in production: …" and fix each item, for example create an administrator or set `FOODIQ_COOKIE_SECURE` |
| Every API call returns 401 | Session expired or cookie blocked. Sign in again; over plain HTTP in development, set `FOODIQ_COOKIE_SECURE=false` |
| Writes return 403 "Missing CSRF header" | Custom clients must send `X-FoodIQ-CSRF: 1` on POST |
| Report PDF returns 503 | No Chromium, Chrome or Edge found. Set `FOODIQ_PDF_BROWSER`; HTML export still works |
| Evidence pages or PDFs unavailable | Source archive not mounted at `archive/…_Compact` |
| Browser shows old behaviour after an upgrade | Static files are served `no-cache`; a normal reload picks up the new version |
| "database is locked" | A long write overlapped another. SQLite serialises writers, so retry. If it recurs, move to PostgreSQL (see the architecture document) |
