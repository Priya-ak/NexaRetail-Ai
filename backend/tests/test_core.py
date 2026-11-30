"""Auth, tenancy, permissions, products, inventory ledger."""
import pytest
from sqlalchemy import select
from app import models as m
from app.core.db import SessionLocal
from .conftest import make_world, stock, Api


# ---------- authentication & permissions ----------
def test_register_login_me_logout(client):
    w = make_world(client)
    me = w["owner"].get("/auth/me").json()
    assert me["role"] == "owner" and "business:write" in me["permissions"]
    assert client.post("/auth/login", json={"email": f"owner{w['i']}@mail.dev", "password": "wrong"}).status_code == 401
    tok = client.post("/auth/login", json={"email": f"owner{w['i']}@mail.dev", "password": "Password1!"}).json()["access_token"]
    api = Api(client, tok)
    assert api.get("/auth/me").status_code == 200
    assert api.post("/auth/logout").status_code == 200
    assert api.get("/auth/me").status_code == 401  # token revoked


def test_unauthenticated_and_invalid_input(client, world):
    assert client.get("/products").status_code == 401
    assert client.get("/products", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert world["owner"].post("/products", {"name": "x", "sku": "S", "selling_price": -5}).status_code == 422
    assert world["owner"].post("/products", {"name": "x", "sku": "S", "selling_price": 5, "business_id": 99}).status_code == 422  # unknown fields rejected


def test_password_reset_flow(client, world):
    r = client.post("/auth/forgot-password", json={"email": f"owner{world['i']}@mail.dev"}).json()
    tok = r["demo_reset_token"]
    assert client.post("/auth/reset-password", json={"token": tok, "new_password": "NewPass123!"}).status_code == 200
    assert client.post("/auth/reset-password", json={"token": tok, "new_password": "Another123!"}).status_code == 400  # single use
    assert client.post("/auth/login", json={"email": f"owner{world['i']}@mail.dev", "password": "NewPass123!"}).status_code == 200


def test_role_permissions(world):
    p = {"name": "N", "sku": "N1", "selling_price": 10}
    assert world["cashier"].post("/products", p).status_code == 403
    assert world["accountant"].post("/products", p).status_code == 403
    assert world["inventory"].post("/products", p).status_code == 201
    assert world["cashier"].post("/inventory/adjustments", {"branch_id": world["A"]["id"], "product_id": world["p1"]["id"], "counted_qty": 99, "reason": "data_correction"}).status_code == 403
    assert world["cashier"].get("/suppliers").status_code == 403
    assert world["cashier"].get("/reports/sales").status_code == 403
    assert world["employee"].post("/sales", {"items": []}).status_code == 403
    assert world["manager"].post("/employees", {"name": "x", "email": "q@mail.dev", "password": "Password1!", "role": "cashier", "branch_id": world["A"]["id"]}).status_code == 403


def test_cannot_change_own_role(world):
    me = world["owner"].get("/auth/me").json()
    emp = world["owner"].get(f"/employees/{me['id']}").json()
    r = world["owner"].put(f"/employees/{me['id']}", {"name": "Owner", "email": emp["email"], "role": "cashier", "branch_id": world["A"]["id"]})
    assert r.status_code == 403


# ---------- tenant & branch isolation ----------
def test_cross_business_isolation(client, world):
    other = make_world(client)
    pid = world["p1"]["id"]
    assert other["owner"].get(f"/products/{pid}").status_code == 404
    assert other["owner"].put(f"/products/{pid}", {"name": "hack", "sku": "H", "selling_price": 1}).status_code == 404
    assert other["owner"].get(f"/inventory/{pid}").status_code == 404
    assert other["owner"].get(f"/branches/{world['A']['id']}").status_code == 404
    # a foreign branch / product id inside a payload is rejected
    r = other["owner"].post("/stock/transfers", {"from_branch_id": world["A"]["id"], "to_branch_id": other["B"]["id"], "items": [{"product_id": pid, "quantity": 1}]})
    assert r.status_code == 404
    ids = {x["id"] for x in other["owner"].get("/products").json()["items"]}
    assert ids == {other["p1"]["id"], other["p2"]["id"]}  # only its own two products are visible


def test_branch_isolation(world):
    A, B = world["A"], world["B"]
    assert world["manager"].get(f"/branches/{B['id']}").status_code == 403
    assert [b["id"] for b in world["manager"].get("/branches").json()] == [A["id"]]
    assert world["manager"].get("/inventory", params={"branch_id": B["id"]}).status_code == 403
    assert world["cashier_b"].post("/sales", {"branch_id": A["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 1}],
                                              "payments": [{"method": "cash", "amount": 500}]}).status_code == 403
    sale = world["cashier"].post("/sales", {"branch_id": A["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 1}], "payments": [{"method": "cash", "amount": 500}]}).json()["sale"]
    assert world["manager_b"].get(f"/sales/{sale['id']}").status_code == 403
    assert world["cashier_b"].get(f"/sales/{sale['id']}").status_code == 403
    assert world["manager"].get(f"/sales/{sale['id']}").status_code == 200


def test_super_admin_has_no_tenant_access(client, world):
    from app.core.security import hash_password
    with SessionLocal() as db:
        db.add(m.User(email=f"sa{world['i']}@mail.dev", name="SA", password_hash=hash_password("Password1!"), is_super_admin=True, email_verified=True))
        db.commit()
    tok = client.post("/auth/login", json={"email": f"sa{world['i']}@mail.dev", "password": "Password1!"}).json()["access_token"]
    sa = Api(client, tok)
    assert sa.get("/admin/overview").status_code == 200
    assert sa.get("/products").status_code == 403 and sa.get("/sales").status_code == 403
    assert world["owner"].get("/admin/overview").status_code == 403
    biz_id = world["owner"].get("/business").json()["id"]
    assert sa.put(f"/admin/businesses/{biz_id}/status", {"status": "inactive"}).status_code == 200
    assert world["owner"].get("/products").status_code == 403  # deactivated business is locked out
    sa.put(f"/admin/businesses/{biz_id}/status", {"status": "active"})


# ---------- products ----------
def test_product_crud_and_uniqueness(world):
    o = world["owner"]
    assert o.post("/products", {"name": "dup", "sku": "P1", "selling_price": 5}).status_code == 409
    assert o.post("/products", {"name": "dup", "sku": "ZZ", "barcode": world["p1"]["barcode"], "selling_price": 5}).status_code == 409
    p = o.post("/products", {"name": "Hat", "sku": "H1", "barcode": "H-111", "selling_price": 120.5}).json()
    assert o.get("/products/barcode/H-111").json()["name"] == "Hat"
    assert o.get("/products/barcode/nope").status_code == 404
    assert o.put(f"/products/{p['id']}", {"name": "Hat 2", "sku": "H1", "barcode": "H-111", "selling_price": 130}).json()["name"] == "Hat 2"
    assert o.delete(f"/products/{p['id']}").status_code == 200
    assert o.get(f"/products/{p['id']}").json()["status"] == "archived"
    assert o.get("/products/barcode/H-111").status_code == 404  # archived products cannot be scanned
    r = o.get("/products", params={"q": "Prod", "sort": "price", "order": "desc", "page_size": 1}).json()
    assert r["total"] == 2 and len(r["items"]) == 1 and r["items"][0]["sku"] == "P2"


def test_csv_import_export(world):
    csv = "name,sku,barcode,category,selling_price,cost_price,tax_rate\nShoe,SH1,SB1,Footwear,999,500,12\nBad,P1,,Footwear,10,5,5\n"
    r = world["owner"].c.post("/products/import", files={"file": ("p.csv", csv, "text/csv")}, headers=world["owner"].h).json()
    assert r["created"] == 1 and len(r["errors"]) == 1  # duplicate SKU reported, import continues
    exp = world["owner"].c.get("/products/export", headers=world["owner"].h)
    assert "SH1" in exp.text and exp.headers["content-type"].startswith("text/csv")


# ---------- inventory ledger ----------
def test_opening_stock_creates_movement(world):
    mv = world["owner"].get("/inventory/movements", params={"product_id": world["p1"]["id"]}).json()["items"]
    assert len(mv) == 1 and mv[0]["movement_type"] == "opening_stock" and mv[0]["quantity_change"] == 20 and mv[0]["balance_after"] == 20
    assert stock(world, world["p1"]) == 20


def test_adjustment_and_negative_prevention(world):
    o, A, p = world["owner"], world["A"], world["p1"]
    r = o.post("/inventory/adjustments", {"branch_id": A["id"], "product_id": p["id"], "counted_qty": 17, "reason": "physical_count"})
    assert r.status_code == 201 and r.json()["difference"] == -3
    assert stock(world, p) == 17
    mv = o.get("/inventory/movements", params={"product_id": p["id"], "movement_type": "adjustment_decrease"}).json()["items"]
    assert mv[0]["quantity_change"] == -3
    assert o.post("/inventory/adjustments", {"branch_id": A["id"], "product_id": p["id"], "counted_qty": 17, "reason": "physical_count"}).status_code == 422  # no change
    assert o.post("/inventory/adjustments", {"branch_id": A["id"], "product_id": p["id"], "counted_qty": 30, "reason": "damaged"}).status_code == 422
    # selling more than on hand is rejected and leaves stock untouched
    big = world["cashier"].post("/sales", {"branch_id": A["id"], "items": [{"product_id": p["id"], "quantity": 18}], "payments": [{"method": "cash", "amount": 9999}]})
    assert big.status_code == 409 and stock(world, p) == 17
    # unauthorised branch manager cannot adjust another branch
    assert world["manager"].post("/inventory/adjustments", {"branch_id": world["B"]["id"], "product_id": p["id"], "counted_qty": 5, "reason": "physical_count"}).status_code == 403


def test_ledger_is_immutable_and_reconciles(world):
    o = world["owner"]
    o.post("/inventory/adjustments", {"branch_id": world["A"]["id"], "product_id": world["p2"]["id"], "counted_qty": 4, "reason": "lost"})
    with SessionLocal() as db:
        mv = db.scalars(select(m.StockMovement).where(m.StockMovement.product_id == world["p2"]["id"])).first()
        mv.reason = "tamper"
        with pytest.raises(ValueError):
            db.commit()
        db.rollback()
        mv = db.scalars(select(m.StockMovement)).first()
        db.delete(mv)
        with pytest.raises(ValueError):
            db.commit()
        db.rollback()
    assert o.get("/inventory/reconcile").json() == {"consistent": True, "mismatches": []}


def test_low_stock_and_valuation(world):
    o, A = world["owner"], world["A"]
    o.post("/inventory/adjustments", {"branch_id": A["id"], "product_id": world["p1"]["id"], "counted_qty": 3, "reason": "physical_count"})
    low = o.get("/inventory/low-stock").json()
    assert [x["sku"] for x in low] == ["P1"] and low[0]["status"] == "low"
    o.post("/inventory/adjustments", {"branch_id": A["id"], "product_id": world["p1"]["id"], "counted_qty": 0, "reason": "physical_count"})
    assert o.get("/inventory", params={"stock_status": "out"}).json()["total"] == 1
    val = o.get("/inventory/valuation").json()
    assert val["total_units"] == 10 and float(val["total_cost_value"]) == 10 * 150  # only P2 (10 x 150) remains
    kinds = {n["kind"] for n in o.get("/notifications").json()["items"]}
    assert {"low_stock", "out_of_stock"} <= kinds
