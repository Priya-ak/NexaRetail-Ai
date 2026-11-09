"""Purchase orders, goods receiving, supplier payments, branch stock transfers."""
from .conftest import stock


def make_po(world, who="inventory", qty=10, branch="A"):
    r = world[who].post("/purchase-orders", {"supplier_id": world["sup"]["id"], "branch_id": world[branch]["id"],
                                             "items": [{"product_id": world["p1"]["id"], "quantity": qty, "unit_cost": 50},
                                                       {"product_id": world["p2"]["id"], "quantity": qty, "unit_cost": 100, "tax_rate": 12, "discount": 20}]})
    assert r.status_code == 201, r.text
    return r.json()


def approved_po(world, qty=10):
    po = make_po(world, qty=qty)
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/submit").status_code == 200
    assert world["owner"].post(f"/purchase-orders/{po['id']}/approve").status_code == 200
    return world["owner"].get(f"/purchase-orders/{po['id']}").json()


def test_po_totals_and_workflow_permissions(world):
    po = make_po(world)
    # P1: 10*50 = 500 + 5%(tax from product default 5) = 25 -> 525 ; P2: 1000-20 = 980 + 12% = 117.6 -> 1097.6
    assert po["status"] == "draft" and float(po["subtotal"]) == 1500.0 and float(po["discount_total"]) == 20.0
    assert round(float(po["tax_total"]), 2) == 142.6 and round(float(po["total"]), 2) == 1622.6
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/approve").status_code == 403     # cannot approve before submit / no permission
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/submit").status_code == 200
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/approve").status_code == 403     # inventory manager lacks approval rights
    assert world["owner"].post(f"/purchase-orders/{po['id']}/receive", {"items": []}).status_code in (409, 422)  # not approved yet
    assert world["owner"].post(f"/purchase-orders/{po['id']}/approve").status_code == 200
    assert world["inventory"].put(f"/purchase-orders/{po['id']}", {"supplier_id": world["sup"]["id"], "branch_id": world["A"]["id"],
                                                                   "items": [{"product_id": world["p1"]["id"], "quantity": 1}]}).status_code == 409  # only drafts editable
    assert world["cashier"].get("/purchase-orders").status_code == 403
    assert world["manager_b"].get(f"/purchase-orders/{po['id']}").status_code == 403              # other branch


def test_draft_edit_and_cancel(world):
    po = make_po(world)
    r = world["inventory"].put(f"/purchase-orders/{po['id']}", {"supplier_id": world["sup"]["id"], "branch_id": world["A"]["id"],
                                                                "items": [{"product_id": world["p1"]["id"], "quantity": 4, "unit_cost": 10}]})
    assert r.status_code == 200 and float(r.json()["subtotal"]) == 40.0 and len(r.json()["items"]) == 1
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/cancel").json()["status"] == "cancelled"
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/submit").status_code == 409


def test_partial_receipt_then_final(world):
    po = approved_po(world)
    i1, i2 = po["items"]
    before1, before2 = stock(world, world["p1"]), stock(world, world["p2"])
    r = world["inventory"].post(f"/purchase-orders/{po['id']}/receive", {"items": [
        {"po_item_id": i1["id"], "received_qty": 6, "damaged_qty": 1}, {"po_item_id": i2["id"], "received_qty": 10}]})
    assert r.status_code == 201, r.text
    assert r.json()["purchase_order"]["status"] == "partially_received"
    assert stock(world, world["p1"]) == before1 + 6 and stock(world, world["p2"]) == before2 + 10   # damaged units excluded
    # cannot receive more than outstanding (3 left on item 1)
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/receive", {"items": [{"po_item_id": i1["id"], "received_qty": 4}]}).status_code == 422
    # inventory manager cannot force an over-receipt; owner can (recorded as an exception)
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/receive", {"items": [{"po_item_id": i1["id"], "received_qty": 4}], "allow_over_receipt": True}).status_code == 422
    fin = world["inventory"].post(f"/purchase-orders/{po['id']}/receive", {"items": [{"po_item_id": i1["id"], "received_qty": 3}]})
    assert fin.status_code == 201 and fin.json()["purchase_order"]["status"] == "received"
    assert stock(world, world["p1"]) == before1 + 9
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/receive", {"items": [{"po_item_id": i1["id"], "received_qty": 1}]}).status_code == 409
    assert world["inventory"].post(f"/purchase-orders/{po['id']}/cancel").status_code == 409
    assert len(world["owner"].get(f"/purchase-orders/{po['id']}").json()["receipts"]) == 2
    assert world["owner"].get("/inventory/reconcile").json()["consistent"] is True
    mv = world["owner"].get("/inventory/movements", params={"movement_type": "purchase_receipt"}).json()["items"]
    assert sum(x["quantity_change"] for x in mv) == 9 + 10


def test_over_receipt_exception_by_owner(world):
    po = approved_po(world, qty=5)
    r = world["owner"].post(f"/purchase-orders/{po['id']}/receive", {"items": [{"po_item_id": po["items"][0]["id"], "received_qty": 7}], "allow_over_receipt": True})
    assert r.status_code == 201 and r.json()["receipt"]["items"][0]["exception"] is True


def test_supplier_payments_and_outstanding(world):
    po = approved_po(world)
    assert world["accountant"].post("/supplier-payments", {"supplier_id": world["sup"]["id"], "po_id": po["id"], "amount": 600, "method": "bank_transfer", "reference": "NEFT1"}).status_code == 201
    s = world["owner"].get(f"/suppliers/{world['sup']['id']}").json()
    assert round(float(s["total_purchased"]), 2) == 1622.6 and float(s["total_paid"]) == 600.0 and round(float(s["outstanding_balance"]), 2) == 1022.6
    assert world["owner"].get(f"/purchase-orders/{po['id']}").json()["payment_status"] == "partial"
    assert world["cashier"].post("/supplier-payments", {"supplier_id": world["sup"]["id"], "amount": 5, "method": "cash"}).status_code == 403
    draft = make_po(world)
    assert world["accountant"].post("/supplier-payments", {"supplier_id": world["sup"]["id"], "po_id": draft["id"], "amount": 5, "method": "cash"}).status_code == 409


# ---------------- transfers ----------------
def new_transfer(world, qty=15, who="inventory"):
    r = world[who].post("/stock/transfers", {"from_branch_id": world["A"]["id"], "to_branch_id": world["B"]["id"],
                                             "items": [{"product_id": world["p1"]["id"], "quantity": qty}]})
    assert r.status_code == 201, r.text
    return r.json()


def test_transfer_full_workflow(world):
    t = new_transfer(world)
    assert t["status"] == "requested" and t["transfer_no"].startswith("TRF-")
    tid = t["id"]
    assert world["inventory"].post(f"/stock/transfers/{tid}/approve").status_code == 403         # inventory mgr cannot approve
    assert world["owner"].post(f"/stock/transfers/{tid}/dispatch").status_code == 409            # must be approved first
    assert world["manager_b"].post(f"/stock/transfers/{tid}/approve").status_code == 403         # only the source branch approves
    assert world["manager"].post(f"/stock/transfers/{tid}/approve").json()["status"] == "approved"
    assert world["manager"].post(f"/stock/transfers/{tid}/dispatch").json()["status"] == "dispatched"
    assert stock(world, world["p1"], "A") == 5 and stock(world, world["p1"], "B") == 0           # source reduced, destination NOT yet increased
    transit = world["owner"].get("/inventory/in-transit").json()
    assert transit[0]["in_transit"] == 15
    item = world["owner"].get(f"/stock/transfers/{tid}").json()["items"][0]
    assert world["manager"].post(f"/stock/transfers/{tid}/receive", {"items": [{"item_id": item["id"], "received_qty": 5}]}).status_code == 403  # wrong branch
    r = world["manager_b"].post(f"/stock/transfers/{tid}/receive", {"items": [{"item_id": item["id"], "received_qty": 10}]})
    assert r.status_code == 200 and r.json()["status"] == "partially_received"
    assert stock(world, world["p1"], "B") == 10 and world["owner"].get("/inventory/in-transit").json()[0]["in_transit"] == 5
    assert world["manager_b"].post(f"/stock/transfers/{tid}/receive", {"items": [{"item_id": item["id"], "received_qty": 6}]}).status_code == 422
    r = world["manager_b"].post(f"/stock/transfers/{tid}/receive", {"items": [{"item_id": item["id"], "received_qty": 5}]})
    assert r.json()["status"] == "received" and stock(world, world["p1"], "B") == 15
    assert world["owner"].get("/inventory/in-transit").json() == []
    assert world["owner"].get("/inventory/reconcile").json()["consistent"] is True
    types = {m["movement_type"] for m in world["owner"].get("/inventory/movements").json()["items"]}
    assert {"transfer_out", "transfer_in"} <= types
    assert world["owner"].get("/stock/transfers", params={"status": "received"}).json()["total"] == 1


def test_transfer_validation_reject_cancel(world):
    assert world["inventory"].post("/stock/transfers", {"from_branch_id": world["A"]["id"], "to_branch_id": world["A"]["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 1}]}).status_code == 422
    assert world["inventory"].post("/stock/transfers", {"from_branch_id": world["A"]["id"], "to_branch_id": world["B"]["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 999}]}).status_code == 409
    t = new_transfer(world, 5)
    assert world["owner"].post(f"/stock/transfers/{t['id']}/reject").json()["status"] == "rejected"
    assert world["owner"].post(f"/stock/transfers/{t['id']}/approve").status_code == 409
    t2 = new_transfer(world, 5)
    assert world["inventory"].post(f"/stock/transfers/{t2['id']}/cancel").json()["status"] == "cancelled"
    assert stock(world, world["p1"], "A") == 20


def test_dispatch_rechecks_stock(world):
    t = new_transfer(world, 15)
    world["owner"].post(f"/stock/transfers/{t['id']}/approve")
    world["owner"].post("/inventory/adjustments", {"branch_id": world["A"]["id"], "product_id": world["p1"]["id"], "counted_qty": 10, "reason": "lost"})
    assert world["owner"].post(f"/stock/transfers/{t['id']}/dispatch").status_code == 409
    assert stock(world, world["p1"], "A") == 10


def test_transfer_shortage_write_off(world):
    t = new_transfer(world, 15)
    tid = t["id"]
    world["owner"].post(f"/stock/transfers/{tid}/approve")
    world["owner"].post(f"/stock/transfers/{tid}/dispatch")
    item = world["owner"].get(f"/stock/transfers/{tid}").json()["items"][0]
    world["manager_b"].post(f"/stock/transfers/{tid}/receive", {"items": [{"item_id": item["id"], "received_qty": 10}]})
    assert world["inventory"].post(f"/stock/transfers/{tid}/write-off", {"reason": "lost in transit"}).status_code == 403   # needs approval right
    assert world["manager"].post(f"/stock/transfers/{tid}/write-off", {"reason": "lost in transit"}).status_code == 403    # destination branch only
    r = world["manager_b"].post(f"/stock/transfers/{tid}/write-off", {"reason": "box lost by courier"})
    assert r.status_code == 200 and r.json()["status"] == "received" and r.json()["items"][0]["written_off_qty"] == 5
    assert world["owner"].get("/inventory/in-transit").json() == []
    assert stock(world, world["p1"], "B") == 10 and stock(world, world["p1"], "A") == 5       # destination never got the 5
    assert world["owner"].get("/inventory/reconcile").json()["consistent"] is True
    assert world["manager_b"].post(f"/stock/transfers/{tid}/write-off", {"reason": "again again"}).status_code == 409
    log = world["owner"].get("/audit-logs", params={"action": "transfer.write_off"}).json()
    assert log["total"] == 1 and log["items"][0]["detail"]["units"] == 5
