"""
Phase 18 claim register: storage, evaluation logging, human review and summary counts.

Rules enforced here:
* claim_text is written once and never updated.
* Every evaluation by the engine is logged in claim_reviews as a SYSTEM action; it only sets proposed_verdict.
* final_verdict is set only by a HUMAN review (APPROVE or OVERRIDE). An override needs a written reason.
* If a re-evaluation changes the proposed verdict of a reviewed claim, the claim returns to AWAITING_REVIEW.
"""
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.app.analytics.repository import _get_sqlite_path, sanitize_for_json
from backend.app.claims.engine import ENGINE_VERSION, VERDICTS, evaluate_claim

SEED_FILE = Path(__file__).resolve().parents[3] / "data" / "claims" / "claim_register_seed.json"
STATUSES = ["AWAITING_REVIEW", "REVIEWED", "NEEDS_EVIDENCE"]
SYSTEM_ACTOR = f"FoodIQ claim engine {ENGINE_VERSION}"
FIELDS = ["claim_id", "claim_text", "claim_source", "claim_source_type", "claim_source_ref", "claim_author", "publication_date",
          "company", "segment", "metric", "reporting_period", "claim_type", "extracted_values", "expected_definition", "checks_json",
          "source_references", "evaluation_method", "limitations", "created_by", "created_at"]


class ClaimError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    c = sqlite3.connect(_get_sqlite_path(db_path))
    c.row_factory = sqlite3.Row
    return c


def _decode(r: Dict[str, Any]) -> Dict[str, Any]:
    for k in ("extracted_values", "checks_json", "source_references", "evaluation_json", "evidence_refs"):
        if k in r and isinstance(r[k], str):
            try:
                r[k] = json.loads(r[k])
            except ValueError:
                pass
    return r


def _log(c, claim_id, actor, actor_type, action, prev, new, proposed=None, final=None, changes=None, reason=None, evidence=None):
    c.execute("INSERT INTO claim_reviews (review_id, claim_id, actor, actor_type, action, previous_status, new_status, proposed_verdict, "
              "final_verdict, changes, reason, evidence_refs, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"CR-{uuid.uuid4().hex[:12]}", claim_id, actor, actor_type, action, prev, new, proposed, final, changes, reason,
               json.dumps(evidence) if evidence is not None else None, _now()))


def _evaluate(claim_id: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Run the engine with no write transaction open (comparison checks log to comparability_evaluations through their
    own connection), then record the result in one short transaction."""
    with _conn(db_path) as c:
        row = c.execute("SELECT * FROM published_claims WHERE claim_id=?", (claim_id,)).fetchone()
    if not row:
        raise ClaimError("Unknown claim")
    claim = dict(row)
    ev = sanitize_for_json(evaluate_claim(claim))
    with _conn(db_path) as c:
        claim = dict(c.execute("SELECT * FROM published_claims WHERE claim_id=?", (claim_id,)).fetchone())
        _record_evaluation(c, claim, ev)
    return ev


def _record_evaluation(c, claim: Dict[str, Any], ev: Dict[str, Any]) -> None:
    claim_id = claim["claim_id"]
    prev_status = claim["reviewer_status"]
    new_status = prev_status
    if prev_status == "REVIEWED" and claim["proposed_verdict"] and ev["proposed_verdict"] != claim["proposed_verdict"]:
        new_status = "AWAITING_REVIEW"  # the evidence changed under a reviewed verdict: re-review required
    c.execute("UPDATE published_claims SET proposed_verdict=?, proposed_rationale=?, evaluation_json=?, evaluated_at=?, engine_version=?, "
              "reviewer_status=? WHERE claim_id=?",
              (ev["proposed_verdict"], ev["rationale"], json.dumps(ev, ensure_ascii=False), ev["evaluated_at"], ev["engine_version"],
               new_status, claim_id))
    refs = sorted({x.get("source_page_id") for r in ev["checks"] for x in (r.get("inputs") or []) if isinstance(x, dict) and x.get("source_page_id")})
    _log(c, claim_id, SYSTEM_ACTOR, "SYSTEM", "SYSTEM_EVALUATION", prev_status, new_status, proposed=ev["proposed_verdict"],
         changes=(f"proposed verdict {claim['proposed_verdict']} -> {ev['proposed_verdict']}" if claim["proposed_verdict"] and claim["proposed_verdict"] != ev["proposed_verdict"] else None),
         reason="Deterministic re-evaluation against the current database.", evidence=refs)


def evaluate(claim_id: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    _evaluate(claim_id, db_path)
    return get_claim(claim_id, db_path)


def create_claim(data: Dict[str, Any], created_by: str, db_path: Optional[str] = None, evaluate_now: bool = True) -> Dict[str, Any]:
    if not (data.get("claim_text") or "").strip():
        raise ClaimError("claim_text is required and is stored exactly as given")
    if data.get("claim_type") not in ("NUMERICAL", "COMPARATIVE", "CAUSAL", "QUALITATIVE", "ACCOUNTING"):
        raise ClaimError("claim_type must be NUMERICAL, COMPARATIVE, CAUSAL, QUALITATIVE or ACCOUNTING")
    if data.get("company") not in ("ETERNAL", "SWIGGY", "BOTH"):
        raise ClaimError("company must be ETERNAL, SWIGGY or BOTH")
    row = {k: data.get(k) for k in FIELDS}
    row["claim_id"] = data.get("claim_id") or f"CLM-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"
    row["claim_source_type"] = data.get("claim_source_type") or "ANALYST_ENTRY"
    row["created_by"] = created_by
    row["created_at"] = data.get("created_at") or _now()
    for k in ("extracted_values", "checks_json", "source_references"):
        if row[k] is not None and not isinstance(row[k], str):
            row[k] = json.dumps(row[k], ensure_ascii=False)
    with _conn(db_path) as c:
        if c.execute("SELECT 1 FROM published_claims WHERE claim_id=?", (row["claim_id"],)).fetchone():
            raise ClaimError("claim_id already exists")
        c.execute(f"INSERT INTO published_claims ({', '.join(FIELDS)}, reviewer_status) VALUES ({', '.join('?' for _ in FIELDS)}, 'AWAITING_REVIEW')",
                  [row[k] for k in FIELDS])
        _log(c, row["claim_id"], created_by, "HUMAN" if created_by != SYSTEM_ACTOR else "SYSTEM", "CREATED", None, "AWAITING_REVIEW",
             reason="Claim entered with its exact published wording.")
    if evaluate_now:
        _evaluate(row["claim_id"], db_path)
    return get_claim(row["claim_id"], db_path)


def review(claim_id: str, reviewer: str, action: str, final_verdict: Optional[str] = None, reason: Optional[str] = None,
           correction: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    reviewer = (reviewer or "").strip()
    first = re.split(r"[\s(]", reviewer.lower(), 1)[0] if reviewer else ""
    if not reviewer or reviewer.lower().startswith("foodiq claim engine") or first in ("system", "ai", "claude", "assistant", "bot"):
        raise ClaimError("A named human reviewer is required; system and AI actors cannot finalise a verdict")
    if action not in ("APPROVE", "OVERRIDE", "RETURN_FOR_EVIDENCE", "REOPEN"):
        raise ClaimError("action must be APPROVE, OVERRIDE, RETURN_FOR_EVIDENCE or REOPEN")
    with _conn(db_path) as c:
        row = c.execute("SELECT * FROM published_claims WHERE claim_id=?", (claim_id,)).fetchone()
        if not row:
            raise ClaimError("Unknown claim")
        claim = dict(row)
        if not claim["proposed_verdict"]:
            raise ClaimError("Run the evaluation before reviewing")
        prev = claim["reviewer_status"]
        if action == "APPROVE":
            final, status = claim["proposed_verdict"], "REVIEWED"
            changes = "Proposed verdict accepted."
        elif action == "OVERRIDE":
            if final_verdict not in VERDICTS:
                raise ClaimError(f"final_verdict must be one of {VERDICTS}")
            if not (reason or "").strip():
                raise ClaimError("An override needs a written reason")
            final, status = final_verdict, "REVIEWED"
            changes = f"Verdict changed from proposed {claim['proposed_verdict']} to {final_verdict}."
        elif action == "RETURN_FOR_EVIDENCE":
            if not (reason or "").strip():
                raise ClaimError("Say what evidence is needed")
            final, status, changes = None, "NEEDS_EVIDENCE", "Returned for evidence."
        else:
            final, status, changes = None, "AWAITING_REVIEW", "Reopened for review."
        c.execute("UPDATE published_claims SET final_verdict=?, reviewer_status=?, correction=COALESCE(?, correction) WHERE claim_id=?",
                  (final, status, correction, claim_id))
        ev = json.loads(claim["evaluation_json"] or "{}")
        refs = sorted({x.get("source_page_id") for r in ev.get("checks", []) for x in (r.get("inputs") or []) if isinstance(x, dict) and x.get("source_page_id")})
        _log(c, claim_id, reviewer, "HUMAN", action, prev, status, proposed=claim["proposed_verdict"], final=final, changes=changes,
             reason=reason, evidence=refs)
    return get_claim(claim_id, db_path)


def get_claim(claim_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with _conn(db_path) as c:
        r = c.execute("SELECT * FROM published_claims WHERE claim_id=?", (claim_id,)).fetchone()
        if not r:
            return None
        claim = _decode(dict(r))
        claim["history"] = [_decode(dict(h)) for h in c.execute("SELECT * FROM claim_reviews WHERE claim_id=? ORDER BY created_at, rowid", (claim_id,))]
    return sanitize_for_json(claim)


def list_claims(company: Optional[str] = None, segment: Optional[str] = None, claim_type: Optional[str] = None,
                verdict: Optional[str] = None, status: Optional[str] = None, search: Optional[str] = None,
                date_from: Optional[str] = None, date_to: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = ("SELECT claim_id, claim_text, claim_source, claim_source_type, claim_author, publication_date, company, segment, metric, "
                 "reporting_period, claim_type, proposed_verdict, final_verdict, reviewer_status FROM published_claims WHERE 1=1"), []
    for col, val in (("company", company), ("segment", segment), ("claim_type", claim_type), ("reviewer_status", status)):
        if val:
            sql += f" AND {col}=?"
            args.append(val)
    if verdict:
        sql += " AND COALESCE(final_verdict, proposed_verdict)=?"
        args.append(verdict)
    if search:
        sql += " AND (lower(claim_text) LIKE ? OR lower(claim_source) LIKE ? OR lower(COALESCE(metric,'')) LIKE ?)"
        args += [f"%{search.lower()}%"] * 3
    if date_from:
        sql += " AND publication_date >= ?"
        args.append(date_from)
    if date_to:
        sql += " AND publication_date <= ?"
        args.append(date_to)
    with _conn(db_path) as c:
        return [dict(r) for r in c.execute(sql + " ORDER BY claim_id", args)]


def summary(db_path: Optional[str] = None) -> Dict[str, Any]:
    with _conn(db_path) as c:
        total = c.execute("SELECT COUNT(*) FROM published_claims").fetchone()[0]
        reviewed = c.execute("SELECT COUNT(*) FROM published_claims WHERE reviewer_status='REVIEWED'").fetchone()[0]
        final = {v: c.execute("SELECT COUNT(*) FROM published_claims WHERE reviewer_status='REVIEWED' AND final_verdict=?", (v,)).fetchone()[0] for v in VERDICTS}
        proposed = {v: c.execute("SELECT COUNT(*) FROM published_claims WHERE proposed_verdict=?", (v,)).fetchone()[0] for v in VERDICTS}
        by_status = {s: c.execute("SELECT COUNT(*) FROM published_claims WHERE reviewer_status=?", (s,)).fetchone()[0] for s in STATUSES}
        by_source = {r[0]: r[1] for r in c.execute("SELECT claim_source_type, COUNT(*) FROM published_claims GROUP BY 1")}
    return {"total_claims": total, "reviewed": reviewed, "awaiting_review": by_status["AWAITING_REVIEW"],
            "needs_evidence": by_status["NEEDS_EVIDENCE"], "final_verdicts": final, "final_denominator": reviewed,
            "proposed_verdicts": proposed, "proposed_denominator": total, "by_source_type": by_source,
            "sample_note": "A manually curated sample, not a statistically representative selection of published claims."}


def correct_metadata(claim_id: str, field: str, value: Any, reason: str, actor: str = SYSTEM_ACTOR,
                     db_path: Optional[str] = None) -> None:
    """Correct a metadata field (never claim_text) and log the change with its reason in the claim history."""
    if field not in ("publication_date", "claim_author", "claim_source", "claim_source_ref", "segment", "reporting_period", "metric"):
        raise ClaimError("Only claim metadata can be corrected; the claim wording is immutable")
    with _conn(db_path) as c:
        row = c.execute(f"SELECT {field}, reviewer_status FROM published_claims WHERE claim_id=?", (claim_id,)).fetchone()
        if not row or row[0] == value:
            return
        c.execute(f"UPDATE published_claims SET {field}=? WHERE claim_id=?", (value, claim_id))
        _log(c, claim_id, actor, "SYSTEM" if actor == SYSTEM_ACTOR else "HUMAN", "METADATA_CORRECTION", row[1], row[1],
             changes=f"{field}: {row[0]!r} -> {value!r}", reason=reason)


def seed_claims(db_path: Optional[str] = None) -> int:
    """Insert curated claims that are not yet in the register. Existing claims, their reviews and history are never touched."""
    if not SEED_FILE.exists():
        return 0
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    n = 0
    with _conn(db_path) as c:
        existing = {r[0] for r in c.execute("SELECT claim_id FROM published_claims")}
    for item in data["claims"]:
        if item["claim_id"] in existing:
            continue
        create_claim(dict(item, created_at=data.get("compiled_on")), created_by=SYSTEM_ACTOR, db_path=db_path)
        n += 1
    return n
