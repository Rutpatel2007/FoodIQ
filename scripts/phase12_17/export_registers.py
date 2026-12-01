"""Export the Phase 12-17 research registers from the live database to CSV (deliverables C, D, E, F).

Run from the repository root:  python scripts/phase12_17/export_registers.py
Read-only: it never writes to the database.
"""
import csv
import json
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB = os.path.join(ROOT, "data", "foodiq.db")
OUT = os.path.join(ROOT, "docs", "registers")


def dump(con, sql, name):
    cur = con.execute(sql)
    cols = [c[0] for c in cur.description]
    rows = cur.fetchall()
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return len(rows)


def main():
    os.makedirs(OUT, exist_ok=True)
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    counts = {}
    counts["metric_definition_register.csv"] = dump(con, "SELECT * FROM metric_contracts ORDER BY contract_id", "metric_definition_register.csv")
    counts["metric_definition_versions.csv"] = dump(con, "SELECT * FROM metric_contract_versions ORDER BY contract_id, version", "metric_definition_versions.csv")
    counts["structural_break_register.csv"] = dump(con, "SELECT * FROM structural_breaks ORDER BY verification_status DESC, break_id", "structural_break_register.csv")
    counts["commitment_register.csv"] = dump(con, "SELECT * FROM commitments ORDER BY commitment_id", "commitment_register.csv")
    counts["comparability_evaluation_log.csv"] = dump(con, "SELECT * FROM comparability_evaluations ", "comparability_evaluation_log.csv")
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    rule_table = next((t for t in ("comparability_rules", "governance_rules") if t in tables), None)
    if rule_table:
        counts["comparability_rule_register.csv"] = dump(con, f"SELECT * FROM {rule_table}", "comparability_rule_register.csv")
    con.close()

    import sys
    sys.path.insert(0, ROOT)
    from backend.app.registry.services import evidence_coverage, validate_registry
    with open(os.path.join(OUT, "evidence_quality.json"), "w", encoding="utf-8") as f:
        json.dump({"coverage": evidence_coverage(), "registry_validation": validate_registry()}, f, indent=2, default=str)
    print(json.dumps(counts, indent=2), "rule_table:", rule_table)


if __name__ == "__main__":
    main()
