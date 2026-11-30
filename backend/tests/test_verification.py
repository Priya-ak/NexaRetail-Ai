"""Email verification for password sign-ups."""
from datetime import datetime, timedelta
import pytest
from app import models as m
from app.api import auth as auth_api
from app.core.config import settings
from app.core.db import SessionLocal
from .conftest import Api, make_world

CRED = "x" * 40


@pytest.fixture()
def strict(monkeypatch):
    monkeypatch.setattr(settings, "require_email_verification", True)
    sent = []
    monkeypatch.setattr(auth_api, "send_mail", lambda to, subj, body: (sent.append((to, subj, body)) or True))
    return sent


def reg(client, email, name="Verify Co"):
    return client.post("/auth/register", json={"business_name": name, "owner_name": "Vera Owner", "email": email, "password": "Password1!"})


def last_code(sent):
    return sent[-1][2].split("code is ")[1][:6]


def test_register_requires_verification_and_emails_code(client, strict):
    r = reg(client, "vera1@verify-test.dev")
    assert r.status_code == 201
    j = r.json()
    assert j["verification_required"] is True and j["email_sent"] is True and "access_token" not in j
    assert "demo_verification_code" not in j                       # real mail was "sent": the code is not leaked in the response
    assert strict[-1][0] == "vera1@verify-test.dev" and len(last_code(strict)) == 6
    assert client.post("/auth/login", json={"email": "vera1@verify-test.dev", "password": "Password1!"}).status_code == 403
    assert client.post("/auth/login", json={"email": "vera1@verify-test.dev", "password": "wrong-pass"}).status_code == 401  # password is checked first


def test_correct_code_verifies_and_logs_in(client, strict):
    reg(client, "vera2@verify-test.dev")
    code = last_code(strict)
    r = client.post("/auth/verify-email", json={"email": "vera2@verify-test.dev", "code": code})
    assert r.status_code == 200
    assert Api(client, r.json()["access_token"]).get("/auth/me").json()["role"] == "owner"
    assert client.post("/auth/login", json={"email": "vera2@verify-test.dev", "password": "Password1!"}).status_code == 200
    assert client.post("/auth/verify-email", json={"email": "vera2@verify-test.dev", "code": code}).status_code == 409   # single use


def test_wrong_codes_lock_the_code_after_five_attempts(client, strict):
    reg(client, "vera3@verify-test.dev")
    good = last_code(strict)
    bad = "000000" if good != "000000" else "111111"
    for _ in range(5):
        assert client.post("/auth/verify-email", json={"email": "vera3@verify-test.dev", "code": bad}).status_code == 400
    assert client.post("/auth/verify-email", json={"email": "vera3@verify-test.dev", "code": good}).status_code == 400   # locked even with the right code
    client.post("/auth/resend-verification", json={"email": "vera3@verify-test.dev"})
    assert client.post("/auth/verify-email", json={"email": "vera3@verify-test.dev", "code": last_code(strict)}).status_code == 200


def test_resend_replaces_old_code_and_expiry_is_enforced(client, strict):
    reg(client, "vera4@verify-test.dev")
    first = last_code(strict)
    client.post("/auth/resend-verification", json={"email": "vera4@verify-test.dev"})
    second = last_code(strict)
    if second != first:  # (a 1-in-a-million collision would make the codes equal)
        assert client.post("/auth/verify-email", json={"email": "vera4@verify-test.dev", "code": first}).status_code == 400
    with SessionLocal() as db:
        v = db.query(m.EmailVerification).filter_by(used=False).order_by(m.EmailVerification.id.desc()).first()
        v.expires_at = datetime.utcnow() - timedelta(minutes=1)
        db.commit()
    assert client.post("/auth/verify-email", json={"email": "vera4@verify-test.dev", "code": second}).status_code == 400


def test_resend_is_rate_limited_and_does_not_reveal_accounts(client, strict):
    reg(client, "vera5@verify-test.dev")
    a = client.post("/auth/resend-verification", json={"email": "vera5@verify-test.dev"})
    b = client.post("/auth/resend-verification", json={"email": "nobody@verify-test.dev"})
    assert a.status_code == b.status_code == 200
    client.post("/auth/resend-verification", json={"email": "vera5@verify-test.dev"})
    client.post("/auth/resend-verification", json={"email": "vera5@verify-test.dev"})  # 3rd allowed request
    assert client.post("/auth/resend-verification", json={"email": "vera5@verify-test.dev"}).status_code == 429
    assert client.post("/auth/verify-email", json={"email": "ghost@verify-test.dev", "code": "123456"}).status_code == 400
    assert client.post("/auth/verify-email", json={"email": "vera5@verify-test.dev", "code": "12ab56"}).status_code == 422


def test_demo_mode_returns_code_only_without_smtp(client, monkeypatch):
    monkeypatch.setattr(settings, "require_email_verification", True)
    monkeypatch.setattr(auth_api, "send_mail", lambda *a: False)       # SMTP not configured
    j = reg(client, "vera6@verify-test.dev").json()
    assert j["email_sent"] is False and len(j["demo_verification_code"]) == 6
    assert client.post("/auth/verify-email", json={"email": "vera6@verify-test.dev", "code": j["demo_verification_code"]}).status_code == 200
    monkeypatch.setattr(settings, "demo_mode", False)
    j2 = reg(client, "vera7@verify-test.dev").json()
    assert "demo_verification_code" not in j2                           # never exposed outside demo mode


def test_switch_off_keeps_old_behaviour(client):
    assert "access_token" in reg(client, "vera8@verify-test.dev").json()


def test_trusted_paths_are_verified(client, monkeypatch):
    w = make_world(client)                                              # employees created by an owner (before enforcing verification)
    monkeypatch.setattr(settings, "require_email_verification", True)
    assert client.post("/auth/login", json={"email": f"cashier{w['i']}@mail.dev", "password": "Password1!"}).status_code == 200
    monkeypatch.setattr(auth_api, "verify_google_token", lambda c: {"sub": "vsub", "email": "gv@verify-test.dev", "email_verified": True, "name": "G V"})
    assert client.post("/auth/google", json={"credential": CRED, "business_name": "G Biz"}).json()["created"] is True
    with SessionLocal() as db:
        assert db.query(m.User).filter_by(email="gv@verify-test.dev").first().email_verified is True


def test_google_signin_defeats_pre_registered_unverified_account(client, strict, monkeypatch):
    """Attacker registers the victim's address with their own password; the victim later proves ownership through Google."""
    reg(client, "victim@verify-test.dev")
    monkeypatch.setattr(auth_api, "verify_google_token", lambda c: {"sub": "victim-sub", "email": "victim@verify-test.dev", "email_verified": True, "name": "Victim"})
    assert client.post("/auth/google", json={"credential": CRED}).status_code == 200
    assert client.post("/auth/login", json={"email": "victim@verify-test.dev", "password": "Password1!"}).status_code == 401   # attacker's password is dead


def test_password_reset_marks_email_verified(client, strict):
    reg(client, "vera9@verify-test.dev")
    client.post("/auth/forgot-password", json={"email": "vera9@verify-test.dev"})
    token = [s for s in strict if "Reset" in s[1]][-1][2].split("\n\n")[1]
    assert client.post("/auth/reset-password", json={"token": token, "new_password": "BrandNew123!"}).status_code == 200
    assert client.post("/auth/login", json={"email": "vera9@verify-test.dev", "password": "BrandNew123!"}).status_code == 200
