import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

# Configure isolated test database BEFORE importing app
TEST_DB = "sqlite:///./test_leadhunter_saas.db"
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ENVIRONMENT"] = "development"
os.environ["DRY_RUN"] = "true"
os.environ["JWT_SECRET_KEY"] = "test-suite-secret-key-not-for-prod-123456"
os.environ["WHATSAPP_WEBHOOK_VERIFY_TOKEN"] = "verify-token-xyz"
os.environ["WHATSAPP_APP_SECRET"] = "meta-secret-xyz"

from backend.db.session import Base, engine
from backend.main import app
from backend.security import is_safe_public_url


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def _register(client: TestClient, email: str, name: str, ws: str, password: str = "StrongPass123!"):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "workspace_name": ws, "password": password},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    headers = {
        "Authorization": f"Bearer {data['access_token']}",
        "X-Workspace-ID": data["active_workspace_id"],
    }
    return data, headers


def test_health_and_security_headers(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["dry_run"] is True
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "SAMEORIGIN"


def test_auth_lifecycle(client):
    reg, headers = _register(client, "owner@acme.com", "Alice Owner", "Acme Corp")
    assert "verification_token_dev" in reg

    # Verify email
    v = client.post("/api/v1/auth/verify-email", json={"token": reg["verification_token_dev"]})
    assert v.status_code == 200

    # /me reflects verified status
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["is_verified"] is True

    # Wrong password rejected
    bad = client.post("/api/v1/auth/login", json={"email": "owner@acme.com", "password": "wrong"})
    assert bad.status_code == 401

    # Forgot & reset password
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "owner@acme.com"})
    assert fp.status_code == 200
    reset_token = fp.json()["reset_token_dev"]
    rp = client.post("/api/v1/auth/reset-password", json={"token": reset_token, "new_password": "NewPassword99!"})
    assert rp.status_code == 200

    ok_login = client.post("/api/v1/auth/login", json={"email": "owner@acme.com", "password": "NewPassword99!"})
    assert ok_login.status_code == 200


def test_workspace_isolation_and_rbac(client):
    alice, alice_h = _register(client, "alice@alpha.io", "Alice Alpha", "Alpha Workspace")
    bob, bob_h = _register(client, "bob@beta.io", "Bob Beta", "Beta Workspace")

    # Alice creates a private lead
    lead_res = client.post(
        "/api/v1/leads",
        headers=alice_h,
        json={"business_name": "Alpha Dental", "category": "Dental Clinic", "city": "Delhi", "phone": "9876543210"},
    )
    assert lead_res.status_code == 201
    lead_id = lead_res.json()["id"]

    # Bob cannot access Alice's lead with his workspace header
    assert client.get(f"/api/v1/leads/{lead_id}", headers=bob_h).status_code == 404
    # Bob cannot spoof Alice's workspace ID
    spoof_h = {"Authorization": bob_h["Authorization"], "X-Workspace-ID": alice["active_workspace_id"]}
    assert client.get("/api/v1/leads", headers=spoof_h).status_code == 403

    # Add Bob as sales_rep in Alice's workspace; RBAC blocks audit logs & approvals
    add = client.post(
        "/api/v1/workspaces/members",
        headers=alice_h,
        json={"email": "bob@beta.io", "role": "sales_rep"},
    )
    assert add.status_code == 201
    bob_in_alice = {"Authorization": bob_h["Authorization"], "X-Workspace-ID": alice["active_workspace_id"]}
    assert client.get("/api/v1/analytics/audit-logs", headers=bob_in_alice).status_code == 403
    assert client.get("/api/v1/analytics/audit-logs", headers=alice_h).status_code == 200


def test_crm_ai_scoring_and_mandatory_approval_gate(client):
    _, headers = _register(client, "team@leadhunter.io", "Owner Lead", "Growth Team")

    # Create lead
    lr = client.post(
        "/api/v1/leads",
        headers=headers,
        json={
            "business_name": "Smile Studio",
            "category": "Dental Clinic",
            "city": "Dehradun",
            "phone": "9811122233",
            "email": "hello@smilestudio.example",
            "rating": 4.8,
            "review_count": 120,
        },
    )
    assert lr.status_code == 201
    lead_id = lr.json()["id"]

    # Add note & contact
    assert client.post(f"/api/v1/leads/{lead_id}/notes", headers=headers, json={"content": "Strong reviews"}).status_code == 201
    assert client.post(f"/api/v1/leads/{lead_id}/contacts", headers=headers, json={"full_name": "Dr. Rao"}).status_code == 201

    # AI analyze (deterministic audit fallback without API key)
    ar = client.post(f"/api/v1/ai/analyze/{lead_id}?use_ai=false", headers=headers)
    assert ar.status_code == 200
    assert ar.json()["analysis"]["analysis_source"] == "verified_audit"
    assert 0 <= ar.json()["score"]["total_score"] <= 100
    assert ar.json()["score"]["tier"] in ("HOT", "WARM", "COLD")

    # Generate outreach draft -> MUST start pending_approval
    dr = client.post(f"/api/v1/ai/generate-outreach/{lead_id}", headers=headers, json={"channel": "email"})
    assert dr.status_code == 200
    msg = dr.json()
    assert msg["approval_status"] == "pending_approval"
    msg_id = msg["id"]

    # MANDATORY GATE: Sending before approval MUST fail with 409
    blocked = client.post(f"/api/v1/outreach/send/{msg_id}", headers=headers)
    assert blocked.status_code == 409

    # Approve then edit -> editing MUST reset approval
    assert client.post(f"/api/v1/outreach/approve/{msg_id}", headers=headers).status_code == 200
    edited = client.patch(f"/api/v1/outreach/messages/{msg_id}", headers=headers, json={"body": "Edited tailored copy."})
    assert edited.status_code == 200
    assert edited.json()["approval_status"] == "pending_approval"
    assert client.post(f"/api/v1/outreach/send/{msg_id}", headers=headers).status_code == 409

    # Re-approve and send in dry-run mode
    assert client.post(f"/api/v1/outreach/approve/{msg_id}", headers=headers).status_code == 200
    sent = client.post(f"/api/v1/outreach/send/{msg_id}", headers=headers)
    assert sent.status_code == 200
    assert sent.json()["delivery_status"] == "dry_run_sent"

    # CSV export
    exp = client.get("/api/v1/leads/export?format=csv", headers=headers)
    assert exp.status_code == 200
    assert "Smile Studio" in exp.text


def test_campaigns_followups_suppressions_and_analytics(client):
    _, headers = _register(client, "ops@leadhunter.io", "Ops Manager", "Ops WS")

    lead_id = client.post(
        "/api/v1/leads",
        headers=headers,
        json={"business_name": "Cafe Aroma", "category": "Cafe", "city": "Mumbai", "email": "owner@cafearoma.example"},
    ).json()["id"]

    camp = client.post("/api/v1/campaigns", headers=headers, json={"name": "Mumbai Cafes"}).json()
    assert camp["status"] == "draft"
    assert client.post(f"/api/v1/campaigns/{camp['id']}/leads", headers=headers, json={"lead_ids": [lead_id]}).json()["added"] == 1
    dup = client.post(f"/api/v1/campaigns/{camp['id']}/duplicate", headers=headers)
    assert dup.status_code == 201

    due_at = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    fu = client.post("/api/v1/followups", headers=headers, json={"lead_id": lead_id, "scheduled_at": due_at, "channel": "email"})
    assert fu.status_code == 201

    # Adding suppression cancels scheduled follow-up & marks lead DNC
    sup = client.post(
        "/api/v1/integrations/suppressions",
        headers=headers,
        json={"channel": "email", "value": "owner@cafearoma.example", "reason": "unsubscribe"},
    )
    assert sup.status_code == 201
    fus = client.get("/api/v1/followups", headers=headers).json()["followups"]
    assert fus[0]["status"] == "suppressed"

    # Analytics reflects real DB counts
    ov = client.get("/api/v1/analytics/overview", headers=headers).json()
    assert ov["kpis"]["total_leads"] == 1


def test_whatsapp_webhook_and_ssrf_guard(client):
    # Verification challenge succeeds with matching token
    ok = client.get("/api/v1/integrations/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=verify-token-xyz&hub.challenge=12345")
    assert ok.status_code == 200
    assert ok.text == "12345"
    bad = client.get("/api/v1/integrations/webhooks/whatsapp?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=12345")
    assert bad.status_code == 403

    # HMAC signature verification
    body = b'{"entry":[]}'
    good_sig = "sha256=" + hmac.new(b"meta-secret-xyz", body, hashlib.sha256).hexdigest()
    assert client.post("/api/v1/integrations/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": good_sig}).status_code == 200
    assert client.post("/api/v1/integrations/webhooks/whatsapp", content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 401

    # SSRF guard blocks local & metadata addresses
    assert is_safe_public_url("http://127.0.0.1:8000/health") is False
    assert is_safe_public_url("http://localhost/admin") is False
    assert is_safe_public_url("http://169.254.169.254/latest/meta-data/") is False
    assert is_safe_public_url("ftp://example.com/file") is False
