"""Google sign-in / sign-up. The Google token check is replaced by a stub: no real Google call is made in tests."""
import pytest
from app.api import auth as auth_api
from app.core import google as g
from app.core.config import settings
from .conftest import Api, make_world

CRED = "x" * 40


def stub(monkeypatch, sub="g-sub-1", email="new.user@gmail-test.dev", verified=True, name="New User"):
    monkeypatch.setattr(auth_api, "verify_google_token", lambda c: {"sub": sub, "email": email, "email_verified": verified, "name": name})


def test_signup_requires_business_name_then_creates_owner(client, monkeypatch):
    stub(monkeypatch, sub="sub-A", email="founder@gmail-test.dev")
    r = client.post("/auth/google", json={"credential": CRED})
    assert r.status_code == 404 and r.json()["detail"] == "signup_required"
    r = client.post("/auth/google", json={"credential": CRED, "business_name": "Google Traders"})
    assert r.status_code == 200 and r.json()["created"] is True
    me = Api(client, r.json()["access_token"]).get("/auth/me").json()
    assert me["role"] == "owner" and me["business"]["name"] == "Google Traders" and me["email"] == "founder@gmail-test.dev"
    # second time: plain sign-in to the same account, no new business
    r2 = client.post("/auth/google", json={"credential": CRED, "business_name": "Ignored Name"})
    assert r2.json()["created"] is False
    assert Api(client, r2.json()["access_token"]).get("/auth/me").json()["business"]["name"] == "Google Traders"
    # the Google-only account has no usable password
    assert client.post("/auth/login", json={"email": "founder@gmail-test.dev", "password": "anything123"}).status_code == 401


def test_existing_employee_is_linked_by_verified_email(client, monkeypatch):
    w = make_world(client)
    email = f"cashier{w['i']}@mail.dev"
    stub(monkeypatch, sub="sub-emp", email=email)
    r = client.post("/auth/google", json={"credential": CRED})
    assert r.status_code == 200 and r.json()["created"] is False
    me = Api(client, r.json()["access_token"]).get("/auth/me").json()
    assert me["role"] == "cashier" and me["business"]["id"] == w["owner"].get("/business").json()["id"]  # same tenant, same role
    # a different Google account cannot take over that email afterwards
    stub(monkeypatch, sub="sub-other", email=email)
    assert client.post("/auth/google", json={"credential": CRED}).status_code == 409


def test_unverified_email_and_deactivated_user_rejected(client, monkeypatch):
    stub(monkeypatch, sub="sub-U", email="unverified@gmail-test.dev", verified=False)
    assert client.post("/auth/google", json={"credential": CRED, "business_name": "Nope Ltd"}).status_code == 401
    w = make_world(client)
    email = f"employee{w['i']}@mail.dev"
    emp_id = [e for e in w["owner"].get("/employees").json() if e["email"] == email][0]["id"]
    w["owner"].delete(f"/employees/{emp_id}")  # membership deactivated -> no active business, but still must not crash
    stub(monkeypatch, sub="sub-D", email=email)
    r = client.post("/auth/google", json={"credential": CRED})
    assert r.status_code == 200
    assert Api(client, r.json()["access_token"]).get("/products").status_code == 403  # no active membership = no tenant data


def test_not_configured_and_invalid_token(client, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    assert client.post("/auth/google", json={"credential": CRED}).status_code == 503
    assert client.get("/auth/config").json() == {"google_client_id": None}
    monkeypatch.setattr(settings, "google_client_id", "123.apps.googleusercontent.com")
    assert client.get("/auth/config").json()["google_client_id"] == "123.apps.googleusercontent.com"
    assert client.post("/auth/google", json={"credential": CRED}).status_code == 401   # junk token is not a JWT
    assert client.post("/auth/google", json={"credential": "short"}).status_code == 422


def test_wrong_audience_is_rejected(monkeypatch):
    """A validly signed Google token for another app's client id must fail."""
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tok = jwt.encode({"iss": "https://accounts.google.com", "sub": "1", "aud": "other-app", "exp": 4102444800, "email": "a@b.dev", "email_verified": True},
                     key, algorithm="RS256", headers={"kid": "k"})
    monkeypatch.setattr(settings, "google_client_id", "mine.apps.googleusercontent.com")

    class FakeClient:
        def get_signing_key_from_jwt(self, t):
            return type("K", (), {"key": key.public_key()})()
    monkeypatch.setattr(g, "_client", FakeClient())
    with pytest.raises(Exception) as e:
        g.verify_google_token(tok)
    assert getattr(e.value, "status_code", None) == 401
    good = jwt.encode({"iss": "https://accounts.google.com", "sub": "1", "aud": "mine.apps.googleusercontent.com", "exp": 4102444800, "email": "A@B.dev", "email_verified": True, "name": "A"},
                      key, algorithm="RS256", headers={"kid": "k"})
    assert g.verify_google_token(good)["email"] == "a@b.dev"
