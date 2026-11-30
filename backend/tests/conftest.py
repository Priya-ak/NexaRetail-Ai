import os, tempfile, itertools

_tmp = tempfile.mkdtemp(prefix="nexa_test_")
# TEST_DATABASE_URL lets the same suite run against PostgreSQL (use a throwaway database!).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{os.path.join(_tmp, 'test.db')}"
os.environ["LOCAL_STORAGE_PATH"] = os.path.join(_tmp, "uploads")
os.environ["DEMO_MODE"] = "true"
os.environ["REQUIRE_EMAIL_VERIFICATION"] = "false"  # bulk tests register users directly; test_verification.py turns it on

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.core.db import Base, engine
from app.api import auth as auth_api

Base.metadata.create_all(engine)
_n = itertools.count(1)


class Api:
    """Thin authenticated client wrapper."""
    def __init__(self, client, token=None):
        self.c, self.h = client, ({"Authorization": f"Bearer {token}"} if token else {})

    def get(self, url, **kw): return self.c.get(url, headers=self.h, **kw)
    def post(self, url, json=None, **kw): return self.c.post(url, json=json, headers=self.h, **kw)
    def put(self, url, json=None, **kw): return self.c.put(url, json=json, headers=self.h, **kw)
    def delete(self, url, **kw): return self.c.delete(url, headers=self.h, **kw)


@pytest.fixture(autouse=True)
def _reset_limits():
    auth_api._attempts.clear()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def make_world(client):
    """Register a fresh business (owner) and create 2 branches, staff for every role and 2 products."""
    i = next(_n)
    r = client.post("/auth/register", json={"business_name": f"Biz {i}", "owner_name": "Owner", "email": f"owner{i}@mail.dev", "password": "Password1!"})
    assert r.status_code == 201, r.text
    owner = Api(client, r.json()["access_token"])
    A = owner.post("/branches", {"name": "Branch A", "code": "A"}).json()
    B = owner.post("/branches", {"name": "Branch B", "code": "B"}).json()

    def staff(role, branch=None, tag=None):
        email = f"{tag or role}{i}@mail.dev"
        r = owner.post("/employees", {"name": f"{role} user", "email": email, "password": "Password1!", "role": role, "branch_id": branch})
        assert r.status_code == 201, r.text
        tok = client.post("/auth/login", json={"email": email, "password": "Password1!"}).json()["access_token"]
        return Api(client, tok)
    w = {"i": i, "owner": owner, "A": A, "B": B,
         "manager": staff("branch_manager", A["id"]), "manager_b": staff("branch_manager", B["id"], "mgrb"),
         "cashier": staff("cashier", A["id"]), "cashier_b": staff("cashier", B["id"], "cashb"),
         "inventory": staff("inventory_manager"), "accountant": staff("accountant"), "employee": staff("employee")}
    cat = owner.post("/categories", {"name": "Tees"}).json()
    sup = owner.post("/suppliers", {"name": "Sup One", "lead_time_days": 5}).json()
    cust = owner.post("/customers", {"name": "Cust One", "phone": "9000000000"}).json()
    w.update(cat=cat, sup=sup, cust=cust)
    mk = lambda sku, price, cost, tax, stock: owner.post("/products", {"name": f"Prod {sku}", "sku": sku, "barcode": f"BC-{i}-{sku}", "category_id": cat["id"],
                                                                      "supplier_id": sup["id"], "selling_price": price, "cost_price": cost, "tax_rate": tax,
                                                                      "min_stock": 5, "reorder_qty": 20, "opening_stock": {str(A["id"]): stock}}).json()
    w["p1"], w["p2"] = mk("P1", 100, 60, 5, 20), mk("P2", 250, 150, 12, 10)
    return w


@pytest.fixture()
def world(client):
    return make_world(client)


def stock(world, product, branch="A"):
    r = world["owner"].get(f"/inventory/{product['id']}").json()
    for b in r["balances"]:
        if b["branch_id"] == world[branch]["id"]:
            return b["quantity_on_hand"]
    return 0


def sell(world, who="cashier", items=None, payments=None, **extra):
    items = items if items is not None else [{"product_id": world["p1"]["id"], "quantity": 2}]
    payments = payments if payments is not None else [{"method": "cash", "amount": 1000}]
    return world[who].post("/sales", {"branch_id": world["A"]["id"], "items": items, "payments": payments, **extra})
