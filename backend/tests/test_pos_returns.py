"""POS checkout, payments, receipts, returns."""
from decimal import Decimal
from .conftest import sell, stock


def test_sale_totals_tax_payment_stock_receipt(world):
    r = sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 2}, {"product_id": world["p2"]["id"], "quantity": 1}],
             payments=[{"method": "cash", "amount": 1000}])
    assert r.status_code == 201, r.text
    d = r.json()
    s = d["sale"]
    # P1: 2 x 100 + 5% = 210 ; P2: 1 x 250 + 12% = 280 ; total 490 ; tax 10 + 30
    assert (float(s["subtotal"]), float(s["tax_total"]), float(s["grand_total"])) == (450.0, 40.0, 490.0)
    assert float(d["change_due"]) == 510.0 and s["payment_status"] == "paid"
    assert float(s["amount_paid"]) == 490.0
    assert stock(world, world["p1"]) == 18 and stock(world, world["p2"]) == 9
    rc = world["cashier"].get(f"/sales/{s['id']}/receipt").json()
    assert rc["invoice_no"].startswith("INV-A-") and rc["cashier"] and rc["customer"]["name"] == "Walk-in Customer"
    assert float(rc["items"][0]["cgst"]) + float(rc["items"][0]["sgst"]) == 10.0
    pays = world["accountant"].get("/payments").json()["items"]
    assert len(pays) == 1 and float(pays[0]["amount"]) == 490.0  # cash tendered is recorded net of change
    mv = world["owner"].get("/inventory/movements", params={"movement_type": "sale"}).json()["items"]
    assert sorted(x["quantity_change"] for x in mv) == [-2, -1]


def test_client_cannot_set_price_or_totals(world):
    r = world["cashier"].post("/sales", {"branch_id": world["A"]["id"], "payments": [{"method": "cash", "amount": 5}],
                                         "items": [{"product_id": world["p1"]["id"], "quantity": 1, "unit_price": 1, "grand_total": 1}]})
    assert r.status_code == 422
    r = sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 1}], payments=[{"method": "cash", "amount": 105}])
    assert float(r.json()["sale"]["grand_total"]) == 105.0  # price comes from the database


def test_invalid_quantities_and_empty_cart(world):
    assert sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 0}]).status_code == 422
    assert sell(world, items=[{"product_id": world["p1"]["id"], "quantity": -3}]).status_code == 422
    assert sell(world, items=[]).status_code == 422
    assert sell(world, items=[{"product_id": 999999, "quantity": 1}]).status_code == 404


def test_idempotent_checkout(world):
    a = sell(world, idempotency_key="k-1")
    b = sell(world, idempotency_key="k-1")
    assert a.status_code == 201 and b.status_code == 200 and b.json()["duplicate"] is True
    assert a.json()["sale"]["id"] == b.json()["sale"]["id"]
    assert stock(world, world["p1"]) == 18  # deducted once


def test_discount_limits(world):
    it = lambda pct: [{"product_id": world["p1"]["id"], "quantity": 1, "discount_pct": pct}]
    assert sell(world, items=it(25)).status_code == 403            # cashier limit is 10%
    ok = sell(world, items=it(10))
    assert ok.status_code == 201 and float(ok.json()["sale"]["discount_total"]) == 10.0
    assert float(ok.json()["sale"]["subtotal"]) == 90.0
    assert sell(world, who="manager", items=it(25)).status_code == 201  # managers may exceed


def test_payments_split_underpay_credit(world):
    p1 = world["p1"]["id"]
    items = [{"product_id": p1, "quantity": 2}]  # total 210
    assert sell(world, items=items, payments=[{"method": "cash", "amount": 100}]).status_code == 422          # underpaid, walk-in
    assert sell(world, items=items, payments=[{"method": "bitcoin", "amount": 210}]).status_code == 422
    split = sell(world, items=items, payments=[{"method": "card", "amount": 110, "reference": "TXN1"}, {"method": "upi", "amount": 100}])
    assert split.status_code == 201 and split.json()["sale"]["payment_status"] == "paid"
    methods = sorted(p["method"] for p in world["owner"].get("/payments").json()["items"])
    assert methods == ["card", "upi"]
    # overpay by card cannot produce change
    assert sell(world, items=items, payments=[{"method": "card", "amount": 300}]).status_code == 422
    # credit sale for a known customer, then settle it
    cr = sell(world, items=items, payments=[{"method": "cash", "amount": 100}], customer_id=world["cust"]["id"])
    assert cr.status_code == 201 and cr.json()["sale"]["payment_status"] == "partial"
    sid = cr.json()["sale"]["id"]
    assert world["accountant"].post("/payments", {"sale_id": sid, "method": "upi", "amount": 500}).status_code == 422
    assert world["accountant"].post("/payments", {"sale_id": sid, "method": "upi", "amount": 110}).status_code == 201
    assert world["owner"].get(f"/sales/{sid}").json()["payment_status"] == "paid"
    assert float(world["owner"].get(f"/customers/{world['cust']['id']}").json()["outstanding_balance"]) == 0.0


def test_tax_inclusive_pricing(world):
    s = world["owner"].get("/business/settings").json()
    s.pop("id"); s.pop("business_id")
    s["prices_include_tax"] = True
    assert world["owner"].put("/business/settings", s).status_code == 200
    r = sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 1}], payments=[{"method": "cash", "amount": 100}])
    sale = r.json()["sale"]
    assert float(sale["grand_total"]) == 100.0 and float(sale["tax_total"]) == 4.76 and float(sale["subtotal"]) == 95.24


def test_historical_invoice_keeps_tax_snapshot(world):
    sid = sell(world).json()["sale"]["id"]
    world["owner"].put(f"/products/{world['p1']['id']}", {"name": "Prod P1", "sku": "P1", "barcode": world["p1"]["barcode"], "selling_price": 999, "tax_rate": 28})
    rc = world["owner"].get(f"/sales/{sid}/receipt").json()
    assert float(rc["items"][0]["unit_price"]) == 100.0 and float(rc["items"][0]["tax_rate"]) == 5.0 and float(rc["grand_total"]) == 210.0


def test_sales_list_scoping(world):
    sell(world)
    sell(world, who="manager")
    assert world["cashier"].get("/sales").json()["total"] == 1       # own transactions only
    assert world["manager"].get("/sales").json()["total"] == 2
    assert world["manager_b"].get("/sales").json()["total"] == 0
    assert world["owner"].get("/sales", params={"rng": "today"}).json()["total"] == 2


# ---------------- returns ----------------
def _sale_with_two_lines(world):
    r = sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 3}, {"product_id": world["p2"]["id"], "quantity": 2}],
             payments=[{"method": "cash", "amount": 2000}])
    sale = r.json()["sale"]
    return sale, world["owner"].get(f"/sales/{sale['id']}").json()["items"]


def test_return_validation_and_refund(world):
    sale, items = _sale_with_two_lines(world)
    i1, i2 = items
    body = lambda iid, q, rs=True: {"items": [{"sale_item_id": iid, "quantity": q, "restock": rs}], "reason": "Size issue", "refund_method": "cash"}
    assert world["cashier"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 1)).status_code == 403      # cashier not permitted
    assert world["manager"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 4)).status_code == 422       # more than sold
    assert world["manager_b"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 1)).status_code == 403     # other branch
    before = stock(world, world["p1"])
    r = world["manager"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 1))
    assert r.status_code == 201 and float(r.json()["refund_amount"]) == 105.0   # 100 + 5% tax
    assert stock(world, world["p1"]) == before + 1                               # restocked via ledger
    assert world["manager"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 3)).status_code == 422       # only 2 left eligible
    last = world["manager"].post(f"/sales/{sale['id']}/returns", body(i1["id"], 2))
    assert last.status_code == 201 and float(last.json()["refund_amount"]) == 210.0
    assert world["owner"].get(f"/sales/{sale['id']}").json()["status"] == "partially_returned"
    out = [p for p in world["owner"].get("/payments", params={"direction": "out"}).json()["items"]]
    assert round(sum(float(p["amount"]) for p in out), 2) == 315.0
    assert len(world["manager"].get(f"/sales/{sale['id']}/returns").json()) == 2


def test_damaged_return_not_restocked(world):
    sale, items = _sale_with_two_lines(world)
    before = stock(world, world["p2"])
    r = world["manager"].post(f"/sales/{sale['id']}/returns", {"items": [{"sale_item_id": items[1]["id"], "quantity": 2, "restock": False}], "reason": "Damaged", "refund_method": "upi"})
    assert r.status_code == 201 and float(r.json()["refund_amount"]) == 560.0
    assert stock(world, world["p2"]) == before                                   # no stock-in for damaged goods
    mv = world["owner"].get("/inventory/movements", params={"movement_type": "customer_return"}).json()["items"]
    assert mv == []
    world["manager"].post(f"/sales/{sale['id']}/returns", {"items": [{"sale_item_id": items[0]["id"], "quantity": 3, "restock": True}], "reason": "x y", "refund_method": "cash"})
    assert world["owner"].get(f"/sales/{sale['id']}").json()["status"] == "returned"
    assert world["owner"].get("/inventory/reconcile").json()["consistent"] is True
