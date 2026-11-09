"""Analytics, AI insights, reports/exports."""
import io
from openpyxl import load_workbook
from .conftest import sell, stock


def seed_sales(world):
    # branch A: 3 sales; branch B needs stock first
    world["owner"].post("/inventory/opening-stock", {"branch_id": world["B"]["id"], "product_id": world["p1"]["id"], "quantity": 50})
    for _ in range(3):
        assert sell(world, items=[{"product_id": world["p1"]["id"], "quantity": 2}, {"product_id": world["p2"]["id"], "quantity": 1}], payments=[{"method": "cash", "amount": 1000}]).status_code == 201
    r = world["cashier_b"].post("/sales", {"branch_id": world["B"]["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 5}], "payments": [{"method": "upi", "amount": 525}]})
    assert r.status_code == 201, r.text


def test_overview_matches_sales(world):
    seed_sales(world)
    d = world["owner"].get("/analytics/overview", params={"rng": "today"}).json()
    k = d["kpis"]
    assert k["transactions"] == 4 and k["revenue"] == 3 * 490 + 525
    assert round(k["net_sales_ex_tax"], 2) == 3 * 450 + 500
    assert k["cogs"] == 3 * (2 * 60 + 150) + 5 * 60 and round(k["gross_profit"], 2) == round(k["net_sales_ex_tax"] - k["cogs"], 2)
    assert [b["revenue"] for b in d["branches"]] == [1470.0, 525.0] and d["branches"][0]["branch"] == "Branch A"
    assert d["top_products"][0]["sku"] == "P1" and d["top_products"][0]["units"] == 11
    assert sum(x["transactions"] for x in d["sales_trend"]) == 4
    assert d["inventory"]["products"] == 2
    assert world["owner"].get("/analytics/overview", params={"rng": "yesterday"}).json()["kpis"]["transactions"] == 0


def test_branch_restricted_analytics_and_filters(world):
    seed_sales(world)
    mgr = world["manager"].get("/analytics/overview", params={"rng": "today"}).json()
    assert mgr["kpis"]["transactions"] == 3 and mgr["branches"] == []
    assert world["manager"].get("/analytics/overview", params={"branch_id": world["B"]["id"]}).status_code == 403
    only_b = world["owner"].get("/analytics/overview", params={"rng": "today", "branch_id": world["B"]["id"]}).json()
    assert only_b["kpis"]["revenue"] == 525.0
    assert world["owner"].get("/analytics/overview", params={"rng": "custom"}).status_code == 422
    assert world["cashier"].get("/analytics/overview").status_code == 403


def test_expenses_and_profit(world):
    seed_sales(world)
    assert world["accountant"].post("/expenses", {"category_name": "Rent", "description": "Shop rent", "amount": 300, "branch_id": world["A"]["id"]}).status_code == 201
    assert world["cashier"].post("/expenses", {"description": "x", "amount": 5}).status_code == 403
    p = world["owner"].get("/analytics/profit", params={"rng": "today"}).json()
    assert p["expenses"] == 300.0 and round(p["net_profit_estimate"], 2) == round(p["gross_profit"] - 300, 2)
    ex = world["accountant"].get("/expenses", params={"rng": "today"}).json()
    assert ex["total"] == 1 and float(ex["total_amount"]) == 300.0


def test_profit_accounts_for_returns(world):
    seed_sales(world)
    sale = world["owner"].get("/sales").json()["items"][-1]
    items = world["owner"].get(f"/sales/{sale['id']}").json()["items"]
    base = world["owner"].get("/analytics/profit", params={"rng": "today"}).json()
    r = world["manager"].post(f"/sales/{sale['id']}/returns", {"items": [{"sale_item_id": items[0]["id"], "quantity": 1, "restock": True}], "reason": "wrong size", "refund_method": "cash"})
    assert r.status_code == 201
    after = world["owner"].get("/analytics/profit", params={"rng": "today"}).json()
    assert after["returns_count"] == 1 and after["refunds"] > 0
    assert round(base["gross_profit"] - after["gross_profit"], 2) == 100 - 60  # lost margin of one restocked unit (net price 100, cost 60)


def test_reorder_suggestions_and_explanation(world):
    seed_sales(world)
    world["owner"].post("/inventory/adjustments", {"branch_id": world["A"]["id"], "product_id": world["p1"]["id"], "counted_qty": 6, "reason": "physical_count"})
    r = world["inventory"].get("/ai/reorder-suggestions").json()
    row = next(x for x in r["items"] if x["sku"] == "P1" and x["branch"] == "Branch A")
    assert row["action"] == "reorder" and row["suggested_qty"] > 0 and "Reorder point" in row["explanation"] and row["lead_time_days"] == 5
    assert "No purchase order is created" in r["note"]
    assert world["cashier"].get("/ai/reorder-suggestions").status_code == 403
    # outstanding PO quantity is netted off
    po = world["inventory"].post("/purchase-orders", {"supplier_id": world["sup"]["id"], "branch_id": world["A"]["id"], "items": [{"product_id": world["p1"]["id"], "quantity": 500, "unit_cost": 50}]}).json()
    world["inventory"].post(f"/purchase-orders/{po['id']}/submit")
    world["owner"].post(f"/purchase-orders/{po['id']}/approve")
    r2 = world["inventory"].get("/ai/reorder-suggestions", params={"include_ok": True}).json()
    row2 = next(x for x in r2["items"] if x["sku"] == "P1" and x["branch"] == "Branch A")
    assert row2["incoming"] == 500 and row2["action"] == "ok"
    assert world["owner"].get("/purchase-orders", params={"status": "approved"}).json()["total"] == 1


def test_insights_do_not_fabricate(world):
    r = world["owner"].get("/ai/insights").json()
    assert r["status"] == "insufficient_data" and r["insights"] == []
    assert world["owner"].get("/ai/sales-trends").json()["status"] == "insufficient_data"


def test_ai_questions_and_daily_summary(world):
    seed_sales(world)
    qs = world["owner"].get("/ai/questions").json()
    assert len(qs) == 6
    a = world["owner"].get("/ai/ask", params={"question_id": "today_sales"}).json()
    assert "4 transactions" in a["answer"]
    assert world["owner"].get("/ai/ask", params={"question_id": "top_branch"}).json()["answer"].startswith("Branch A")
    assert world["owner"].get("/ai/ask", params={"question_id": "DROP TABLE"}).status_code == 404
    assert world["manager"].get("/ai/ask", params={"question_id": "top_branch"}).status_code == 403
    d = world["owner"].get("/ai/daily-summary").json()
    assert d["transactions"] == 4 and d["total_sales"] == 1995.0 and any("estimate" in n for n in d["notes"])


def test_forecast_baseline_vs_linear():
    from app.ml.forecast import forecast
    assert forecast([1, 2, 3])["status"] == "insufficient_data"
    trend = forecast([float(i) for i in range(1, 41)])
    assert trend["status"] == "ok" and trend["model"] == "linear_trend" and trend["forecast"][0] > 40
    flat = forecast([10.0, 12.0] * 20)
    assert flat["status"] == "ok" and flat["model"] == "moving_average_7d"


# ---------------- reports ----------------
def test_reports_json_and_xlsx(world):
    seed_sales(world)
    j = world["accountant"].get("/reports/sales").json()
    assert j["total_rows"] == 4 and j["headers"][0] == "Invoice"
    r = world["accountant"].c.get("/reports/export", params={"name": "sales"}, headers=world["accountant"].h)
    assert r.status_code == 200 and "spreadsheetml" in r.headers["content-type"]
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["A4"].value == "Invoice" and ws.max_row == 4 + 4 + 1   # header + 4 rows + total
    assert ws.cell(row=9, column=1).value == "TOTAL" and "SUM" in str(ws.cell(row=9, column=9).value)
    only_b = world["owner"].get("/reports/sales", params={"branch_id": world["B"]["id"]}).json()
    assert only_b["total_rows"] == 1


def test_all_reports_run_and_are_permissioned(world):
    seed_sales(world)
    names = [c["name"] for c in world["owner"].get("/reports").json()]
    assert len(names) == 19
    for n in names:
        r = world["owner"].get(f"/reports/{n}")
        assert r.status_code == 200, (n, r.text)
        x = world["owner"].c.get("/reports/export", params={"name": n}, headers=world["owner"].h)
        assert x.status_code == 200 and x.content[:2] == b"PK", n
    assert world["inventory"].get("/reports/inventory").status_code == 200
    assert world["inventory"].get("/reports/sales").status_code == 403       # no sales/financial reports for inventory manager
    assert world["accountant"].get("/reports/stock-movements").status_code == 403
    assert world["accountant"].get("/reports/profit").status_code == 200
    assert world["manager"].get("/reports/profit").status_code == 403
    assert world["cashier"].get("/reports/export", params={"name": "sales"}).status_code == 403
    assert world["manager"].get("/reports/sales", params={"branch_id": world["B"]["id"]}).status_code == 403
    assert world["owner"].get("/reports/nope").status_code == 404
    assert world["owner"].get("/reports/sales", params={"start": "2026-02-01", "end": "2026-01-01"}).status_code == 422


def test_notifications_and_audit(world):
    seed_sales(world)
    n = world["owner"].get("/notifications").json()
    assert n["unread"] >= 1 and any(x["kind"] == "employee_created" for x in n["items"])
    nid = n["items"][0]["id"]
    assert world["owner"].post(f"/notifications/{nid}/read").json()["is_read"] is True
    assert world["owner"].get("/notifications", params={"unread": True}).json()["unread"] == n["unread"] - 1
    logs = world["owner"].get("/audit-logs", params={"action": "sale"}).json()
    assert logs["total"] == 4
    assert world["cashier"].get("/audit-logs").status_code == 403


def test_notification_read_state_is_per_user(world):
    seed_sales(world)
    o_before = world["owner"].get("/notifications").json()["unread"]
    m_before = world["manager"].get("/notifications").json()["unread"]
    assert o_before >= 1
    world["owner"].post("/notifications/read-all")
    assert world["owner"].get("/notifications").json()["unread"] == 0
    assert world["manager"].get("/notifications").json()["unread"] == m_before      # untouched for another user
    first = world["manager"].get("/notifications").json()["items"]
    if first:
        assert world["manager"].post(f"/notifications/{first[0]['id']}/read").json()["is_read"] is True
        assert world["manager"].get("/notifications").json()["unread"] == m_before - 1
    other_branch = [n for n in world["owner"].get("/notifications").json()["items"] if n["branch_id"] == world["B"]["id"]]
    for n in other_branch:
        assert world["manager"].post(f"/notifications/{n['id']}/read").status_code == 403
