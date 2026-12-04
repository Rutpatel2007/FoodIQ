# Scripts

Run every script from the repository root.

| Folder / file | What it is for |
|---|---|
| `ops/backup.py` | Current backup tool: online backup with manifest, `verify`, `restore-test`, `archive-manifest` (see `docs/OPERATIONS.md`) |
| `ops/perf.py` | Response-time measurements against a running server |
| `backup_db.py`, `restore_db.py` | Older backup and restore helpers, still used by the Phase 9/10 tests |
| `milestone1/` | Milestone 1 evidence builders: Swiggy text match and row-aware verification, sentence finder (read-only review aids) |
| `phase11/` | Builds the Eternal correction register from the source transcription |
| `phase12_17/` | Exports the research registers in `docs/registers/` from the live database (read-only) |

The evidence scripts in `milestone1/`, `phase11/` and `phase12_17/` are kept at the paths the audit reports cite.
