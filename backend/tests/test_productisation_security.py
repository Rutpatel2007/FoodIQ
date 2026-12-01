"""
Productisation 3: authentication, authorisation, CSRF, audit log and application-security checks.
"""
import io
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.main import app
from backend.app.security import auth


def anon():
    return TestClient(app, anonymous=True)


def signed_in(username, password):
    c = TestClient(app, anonymous=True)
    r = c.post("/api/v1/auth/login", json={"username": username, "password": password}, headers={"x-foodiq-csrf": "1"})
    assert r.status_code == 200, r.text
    c.headers["x-foodiq-csrf"] = "1"
    return c


@pytest.fixture(scope="module")
def users():
    pw = {}
    for role in ("viewer", "analyst", "reviewer"):
        name, p = f"sec-{role}", f"Sec-{role}-Passw0rd!"
        if not auth.get_user(name):
            auth.create_user(name, f"Security {role.title()}", role, p, actor="pytest")
        pw[role] = (name, p)
    return pw


def test_api_requires_sign_in_but_health_and_login_page_are_public():
    c = anon()
    assert c.get("/api/v1/registry/metrics").status_code == 401
    assert c.get("/api/v1/claims").status_code == 401
    assert c.get("/api/v1/evidence/documents/SWIGGY-Q2FY27/pdf").status_code == 401  # PDFs too
    assert c.get("/api/v1/health").status_code == 200
    assert c.get("/").status_code == 200 and c.get("/api/v1/auth/me").json()["data"] is None


def test_passwords_are_hashed_and_policy_enforced():
    with sqlite3.connect(_get_sqlite_path()) as c:
        for (h,) in c.execute("SELECT password_hash FROM users"):
            assert h.startswith("scrypt$") and "Passw0rd" not in h
    with pytest.raises(auth.AuthError):
        auth.create_user("weak-user", "Weak", "viewer", "short1A")
    with pytest.raises(auth.AuthError):
        auth.create_user("weak-user", "Weak", "viewer", "alllowercase123")


def test_login_lockout_after_repeated_failures(users):
    name, good = users["viewer"]
    c = anon()
    for _ in range(auth.MAX_FAILED):
        assert c.post("/api/v1/auth/login", json={"username": name, "password": "wrong-Passw0rd"}, headers={"x-foodiq-csrf": "1"}).status_code == 401
    r = c.post("/api/v1/auth/login", json={"username": name, "password": good}, headers={"x-foodiq-csrf": "1"})
    assert r.status_code == 401 and "Too many" in r.json()["detail"]
    with sqlite3.connect(_get_sqlite_path()) as db:
        db.execute("UPDATE users SET locked_until=NULL, failed_logins=0 WHERE username=?", (name,))
    assert any(e["action"] == "LOGIN_BLOCKED_LOCKED" for e in auth.list_audit(50))


def test_unknown_user_and_wrong_password_give_the_same_message(users):
    c = anon()
    a = c.post("/api/v1/auth/login", json={"username": "nobody-here", "password": "x"}, headers={"x-foodiq-csrf": "1"}).json()["detail"]
    b = c.post("/api/v1/auth/login", json={"username": users["analyst"][0], "password": "x"}, headers={"x-foodiq-csrf": "1"}).json()["detail"]
    assert a == b


def test_roles_are_enforced(users):
    viewer = signed_in(*users["viewer"])
    analyst = signed_in(*users["analyst"])
    reviewer = signed_in(*users["reviewer"])
    assert viewer.get("/api/v1/claims").status_code == 200
    assert viewer.post("/api/v1/research-reports", json={"report_type": "DATA_QUALITY", "params": {}}).status_code == 403
    assert analyst.post("/api/v1/research-reports", json={"report_type": "DATA_QUALITY", "params": {}}).status_code == 200
    assert analyst.post("/api/v1/claims/CLM-SW-001/review", json={"action": "APPROVE"}).status_code == 403
    r = reviewer.post("/api/v1/claims/CLM-SW-007/review", json={"action": "APPROVE", "reviewer": "Somebody Else"})
    assert r.status_code == 200 and r.json()["data"]["history"][-1]["actor"] == "Security Reviewer (sec-reviewer)"  # identity from the session
    assert reviewer.get("/api/v1/admin/users").status_code == 403 and reviewer.get("/api/v1/admin/audit").status_code == 403
    assert analyst.post("/api/v1/disclosures/DISC-X/approve", json={}).status_code == 403


def test_csrf_header_required_for_writes(users):
    c = signed_in(*users["analyst"])
    del c.headers["x-foodiq-csrf"]
    assert c.post("/api/v1/research-reports", json={"report_type": "DATA_QUALITY", "params": {}}).status_code == 403


def test_logout_ends_the_session(users):
    c = signed_in(*users["viewer"])
    assert c.post("/api/v1/auth/logout").status_code == 200
    assert c.get("/api/v1/claims").status_code == 401


def test_audit_log_is_append_only_and_records_actions(users):
    acts = {e["action"] for e in auth.list_audit(500)}
    assert {"LOGIN", "LOGIN_FAILED", "USER_CREATED", "REPORT_GENERATED", "CLAIM_REVIEWED"} <= acts
    with sqlite3.connect(_get_sqlite_path()) as c:
        with pytest.raises(sqlite3.DatabaseError):
            c.execute("UPDATE audit_events SET actor='x'")
        with pytest.raises(sqlite3.DatabaseError):
            c.execute("DELETE FROM audit_events")


def test_admin_cannot_lock_themselves_out():
    with pytest.raises(auth.AuthError):
        auth.update_user("test-admin", actor="test-admin", role="viewer")


def test_upload_cannot_write_outside_the_upload_folder():
    c = TestClient(app)
    files = {"file": ("../../backend/app/pwned.py", b"%PDF-1.4 test " + b"x" * 10, "application/pdf")}
    r = c.post("/api/v1/disclosures/upload", data={"company_id": "ETERNAL", "document_title": "t", "reporting_period": "Q3 FY27"}, files=files)
    assert r.status_code == 200
    from pathlib import Path
    root = Path(_get_sqlite_path()).resolve().parent.parent
    assert not (root / "backend" / "app" / "pwned.py").exists()
    bad = c.post("/api/v1/disclosures/upload", data={"company_id": "ETERNAL", "document_title": "t", "reporting_period": "Q3 FY27"},
                 files={"file": ("x.exe", b"MZ\x90\x00 not a pdf", "application/octet-stream")})
    assert bad.status_code == 422


def test_sql_injection_and_xss_inputs_are_inert():
    c = TestClient(app)
    r = c.get("/api/v1/claims", params={"search": "' OR 1=1; DROP TABLE published_claims; --"})
    assert r.status_code == 200 and r.json()["data"] == []
    assert c.get("/api/v1/claims/summary").json()["data"]["total_claims"] > 0
    r = c.get("/api/v1/registry/metrics/%27%20OR%201%3D1--")
    assert r.status_code == 404
    xss = '<script>alert(1)</script> Instamart GOV grew.'
    made = c.post("/api/v1/claims", json={"claim_text": xss, "claim_source": "XSS test", "company": "SWIGGY", "claim_type": "QUALITATIVE"}).json()["data"]
    assert made["claim_text"] == xss  # stored verbatim; the UI escapes it (research.esc) and reports escape HTML


def test_security_headers_and_no_internal_paths_exposed():
    c = TestClient(app)
    r = c.get("/api/v1/evidence/documents")
    for h in ("x-content-type-options", "x-frame-options", "content-security-policy", "x-request-id"):
        assert h in r.headers
    body = r.text
    assert "C:\\\\" not in body and "/Users/" not in body and "file_path" not in body


def test_pdf_endpoint_rejects_traversal_ids():
    c = TestClient(app)
    for bad in ("..%2F..%2Fdata%2Ffoodiq.db", "SWIGGY-Q2FY27%2F..%2F..", "NOPE"):
        assert c.get(f"/api/v1/evidence/documents/{bad}/pdf").status_code in (404, 422)
