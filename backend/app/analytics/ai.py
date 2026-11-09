"""Rule-based, CPU-only business insights. Every insight is computed from real rows and states its period.
No LLM, no external API, no free-form SQL: questions map to fixed, permission-checked functions."""
import math
from datetime import date, datetime, timedelta
from fastapi import HTTPException
from sqlalchemy import func, select
from .. import models as m
from ..ml.forecast import forecast
from . import stats

MIN_SALES = 10


def _rev(ctx, a, b, bid=None, branch_filter=None):
    w, _ = stats.sale_where(ctx, a, b, bid)
    if branch_filter:
        w.append(m.Sale.branch_id == branch_filter)
    c, r = ctx.db.execute(select(func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0)).where(*w)).one()
    return c, float(r)


def _ins(kind, severity, title, detail, basis, data=None):
    return {"type": kind, "severity": severity, "title": title, "detail": detail, "basis": basis, "data": data or {}}


def insights(ctx, branch_id=None) -> dict:
    now = datetime.combine(date.today() + timedelta(days=1), datetime.min.time())
    cur_a, prev_a = now - timedelta(days=30), now - timedelta(days=60)
    basis = f"{cur_a.date()} to {(now - timedelta(days=1)).date()} vs previous 30 days"
    n_cur, r_cur = _rev(ctx, cur_a, now, branch_id)
    n_prev, r_prev = _rev(ctx, prev_a, cur_a, branch_id)
    if n_cur < MIN_SALES:
        return {"status": "insufficient_data", "message": f"Only {n_cur} sales in the last 30 days; at least {MIN_SALES} are needed for reliable insights.", "insights": []}
    out = []
    if n_prev >= MIN_SALES and r_prev > 0:
        ch = (r_cur - r_prev) / r_prev * 100
        if abs(ch) >= 5:
            out.append(_ins("sales_trend", "positive" if ch > 0 else "warning", f"Sales {'increased' if ch > 0 else 'decreased'} {abs(ch):.1f}%",
                            f"Revenue was {r_cur:,.0f} compared with {r_prev:,.0f} in the previous period.", basis, {"current": r_cur, "previous": r_prev}))
        else:
            out.append(_ins("sales_trend", "info", "Sales are stable", f"Revenue changed by {ch:+.1f}% ({r_cur:,.0f} vs {r_prev:,.0f}).", basis))
    # branches
    if not ctx.restricted and not branch_id:
        brs = stats.branch_comparison(ctx, cur_a, now)
        if len(brs) > 1:
            avg = sum(b["revenue"] for b in brs) / len(brs)
            for br in brs:
                _, rp = _rev(ctx, prev_a, cur_a, None, br["branch_id"])
                if rp > 0 and br["revenue"] < rp * 0.85:
                    out.append(_ins("branch_decline", "warning", f"{br['branch']} sales dropped {(1 - br['revenue'] / rp) * 100:.0f}%",
                                    f"{br['revenue']:,.0f} vs {rp:,.0f} in the previous 30 days.", basis, br))
            low = min(brs, key=lambda x: x["revenue"])
            if avg > 0 and low["revenue"] < avg * 0.6:
                out.append(_ins("branch_low", "warning", f"{low['branch']} is below the other branches",
                                f"Revenue {low['revenue']:,.0f} is {low['revenue'] / avg * 100:.0f}% of the branch average ({avg:,.0f}).", basis, low))
    # category share
    cats = stats.category_performance(ctx, cur_a, now, branch_id)
    if cats and cats[0]["share_pct"] >= 35 and len(cats) > 1:
        out.append(_ins("category_share", "info", f"{cats[0]['category']} drives {cats[0]['share_pct']}% of revenue",
                        "A large share of sales comes from one category; check stock depth and supplier dependence.", basis, cats[0]))
    # weekend vs weekday
    daily = stats.sales_series(ctx, cur_a, now, branch_id)
    we = [d["revenue"] for d in daily if date.fromisoformat(d["date"]).weekday() >= 5]
    wd = [d["revenue"] for d in daily if date.fromisoformat(d["date"]).weekday() < 5]
    if len(we) >= 4 and len(wd) >= 10 and sum(wd) > 0:
        a_we, a_wd = sum(we) / len(we), sum(wd) / len(wd)
        if a_we > a_wd * 1.15:
            out.append(_ins("weekend", "info", "Weekend sales are higher than weekdays", f"Average weekend day {a_we:,.0f} vs weekday {a_wd:,.0f}.", basis))
        elif a_we < a_wd * 0.85:
            out.append(_ins("weekend", "info", "Weekday sales are higher than weekends", f"Average weekday {a_wd:,.0f} vs weekend day {a_we:,.0f}.", basis))
    # accelerating products (last 14d vs the 14d before)
    mid, start = now - timedelta(days=14), now - timedelta(days=28)
    def units(a, b):
        w, _ = stats.sale_where(ctx, a, b, branch_id)
        return {pid: int(u) for pid, u in ctx.db.execute(select(m.SaleItem.product_id, func.sum(m.SaleItem.quantity)).join(
            m.Sale, m.Sale.id == m.SaleItem.sale_id).where(*w).group_by(m.SaleItem.product_id))}
    u_new, u_old = units(mid, now), units(start, mid)
    fast = sorted(((pid, u, u_old.get(pid, 0)) for pid, u in u_new.items() if u >= 10 and u >= max(u_old.get(pid, 0), 1) * 1.5), key=lambda x: -x[1])[:3]
    for pid, u, o in fast:
        p = ctx.db.get(m.Product, pid)
        out.append(_ins("product_fast", "positive", f"{p.name} is selling faster than usual", f"{u} units in the last 14 days vs {o} in the 14 days before.",
                        f"{mid.date()} to {(now - timedelta(days=1)).date()} vs previous 14 days", {"product_id": pid}))
    # dead stock
    bid = ctx.resolve_branch(branch_id)
    sold = select(m.SaleItem.product_id).join(m.Sale, m.Sale.id == m.SaleItem.sale_id).where(m.Sale.business_id == ctx.business_id, m.Sale.sold_at >= cur_a)
    dq = (select(m.Product.name, func.sum(m.InventoryBalance.quantity_on_hand)).join(m.InventoryBalance, m.InventoryBalance.product_id == m.Product.id)
          .where(m.Product.business_id == ctx.business_id, m.Product.status == "active", m.Product.id.not_in(sold))
          .group_by(m.Product.id, m.Product.name).having(func.sum(m.InventoryBalance.quantity_on_hand) > 0))
    if bid:
        dq = dq.where(m.InventoryBalance.branch_id == bid)
    dead = ctx.db.execute(dq.order_by(func.sum(m.InventoryBalance.quantity_on_hand).desc()).limit(5)).all()
    if dead:
        out.append(_ins("dead_stock", "warning", f"{len(dead)}+ products have not sold in 30 days",
                        "Examples: " + ", ".join(f"{n} ({int(q)} in stock)" for n, q in dead[:3]), basis, {"products": [n for n, _ in dead]}))
    return {"status": "ok", "period": basis, "insights": out}


def reorder_suggestions(ctx, branch_id=None, include_ok=False) -> dict:
    db, st = ctx.db, ctx.settings
    bid = ctx.resolve_branch(branch_id)
    today = date.today()
    first = db.scalar(select(func.min(m.Sale.sold_at)).where(m.Sale.business_id == ctx.business_id))
    window = 30 if not first else max(7, min(30, (today - first.date()).days + 1))
    a = datetime.combine(today, datetime.min.time()) - timedelta(days=window - 1)
    b = datetime.combine(today + timedelta(days=1), datetime.min.time())
    w, _ = stats.sale_where(ctx, a, b, bid)
    demand = {(br, pid): int(u) for br, pid, u in db.execute(select(m.Sale.branch_id, m.SaleItem.product_id, func.sum(m.SaleItem.quantity))
                                                           .join(m.Sale, m.Sale.id == m.SaleItem.sale_id).where(*w).group_by(m.Sale.branch_id, m.SaleItem.product_id))}
    incoming_po = {(br, pid): int(q) for br, pid, q in db.execute(
        select(m.PurchaseOrder.branch_id, m.PurchaseOrderItem.product_id,
               func.sum(m.PurchaseOrderItem.quantity - m.PurchaseOrderItem.received_qty - m.PurchaseOrderItem.damaged_qty))
        .join(m.PurchaseOrder, m.PurchaseOrder.id == m.PurchaseOrderItem.po_id)
        .where(m.PurchaseOrder.business_id == ctx.business_id, m.PurchaseOrder.status.in_(["approved", "partially_received"]))
        .group_by(m.PurchaseOrder.branch_id, m.PurchaseOrderItem.product_id))}
    incoming_tr = {(br, pid): int(q) for br, pid, q in db.execute(
        select(m.StockTransfer.to_branch_id, m.StockTransferItem.product_id, func.sum(m.StockTransferItem.dispatched_qty - m.StockTransferItem.received_qty - m.StockTransferItem.written_off_qty))
        .join(m.StockTransfer, m.StockTransfer.id == m.StockTransferItem.transfer_id)
        .where(m.StockTransfer.business_id == ctx.business_id, m.StockTransfer.status.in_(["dispatched", "partially_received"]))
        .group_by(m.StockTransfer.to_branch_id, m.StockTransferItem.product_id))}
    q = (select(m.InventoryBalance, m.Product, m.Branch.name, func.coalesce(m.Supplier.lead_time_days, st.default_lead_time_days))
         .join(m.Product, m.Product.id == m.InventoryBalance.product_id).join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id)
         .outerjoin(m.Supplier, m.Supplier.id == m.Product.supplier_id)
         .where(m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active"))
    if bid:
        q = q.where(m.InventoryBalance.branch_id == bid)
    out = []
    for bal, p, bname, lead in db.execute(q):
        key = (bal.branch_id, p.id)
        avg = demand.get(key, 0) / window
        incoming = incoming_po.get(key, 0) + incoming_tr.get(key, 0)
        stock = bal.quantity_on_hand
        if avg > 0:
            safety = math.ceil(avg * st.safety_stock_days)
            rop = avg * lead + safety
            target = avg * (lead + st.review_period_days) + safety
            need = target - (stock + incoming)
            qty = max(0, math.ceil(need))
            reorder = (stock + incoming) <= rop
            why = (f"Reorder point = avg daily demand ({avg:.2f}) x lead time ({lead}d) + safety stock ({safety}) = {rop:.1f}. "
                   f"Target = {avg:.2f} x ({lead}+{st.review_period_days})d + {safety} = {target:.1f}. "
                   f"Suggested = target - stock ({stock}) - incoming ({incoming}).")
            cover = round(stock / avg, 1)
        else:  # no sales history in the window: fall back to the configured minimum level
            level = bal.reorder_level if bal.reorder_level is not None else p.min_stock
            rop, reorder = level, (stock + incoming) <= level
            qty = max(0, p.reorder_qty if reorder else 0)
            why = f"No sales in the last {window} days; using the minimum stock level ({level}) and the product's default reorder quantity."
            cover = None
        if reorder or include_ok:
            out.append({"product_id": p.id, "name": p.name, "sku": p.sku, "branch_id": bal.branch_id, "branch": bname,
                        "stock": stock, "incoming": incoming, "avg_daily_demand": round(avg, 2), "lead_time_days": lead,
                        "reorder_point": round(rop, 1), "days_of_cover": cover, "suggested_qty": qty if reorder else 0,
                        "action": "reorder" if reorder else "ok", "explanation": why,
                        "risk": "high" if (cover is not None and cover < lead) or stock == 0 else "medium"})
    out.sort(key=lambda r: (r["action"] != "reorder", r["days_of_cover"] if r["days_of_cover"] is not None else 9999))
    return {"window_days": window, "note": "Suggestions only. No purchase order is created automatically; review before ordering.",
            "items": out[:300]}


def sales_forecast(ctx, branch_id=None, horizon=7) -> dict:
    today = date.today()
    a = datetime.combine(today, datetime.min.time()) - timedelta(days=59)
    b = datetime.combine(today + timedelta(days=1), datetime.min.time())
    daily = stats.sales_series(ctx, a, b, branch_id)
    res = forecast([d["revenue"] for d in daily], horizon)
    res["history_days"] = len(daily)
    if res["status"] == "ok":
        res["dates"] = [str(today + timedelta(days=i + 1)) for i in range(horizon)]
    return res


def daily_summary(ctx, day: date | None = None, branch_id=None) -> dict:
    day = day or date.today()
    a, b = datetime.combine(day, datetime.min.time()), datetime.combine(day + timedelta(days=1), datetime.min.time())
    k = stats.profit(ctx, a, b, branch_id)
    prod = stats.product_performance(ctx, a, b, branch_id, 5)
    lows = ctx.db.execute(select(m.Product.name, m.InventoryBalance.quantity_on_hand, m.Branch.name).join(m.Product, m.Product.id == m.InventoryBalance.product_id)
                          .join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id)
                          .where(m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active",
                                 m.InventoryBalance.quantity_on_hand <= func.coalesce(m.InventoryBalance.reorder_level, m.Product.min_stock),
                                 *( [m.InventoryBalance.branch_id == ctx.branch_id] if ctx.restricted else []))
                          .order_by(m.InventoryBalance.quantity_on_hand).limit(10)).all()
    return {"date": str(day), "total_sales": k["revenue"], "transactions": k["transactions"], "avg_transaction_value": k["avg_ticket"],
            "returns": {"count": k["returns_count"], "amount": k["refunds"]}, "expenses": k["expenses"],
            "estimated_gross_profit": k["gross_profit"], "top_products": prod["top"],
            "low_stock": [{"product": n, "quantity": int(q), "branch": bn} for n, q, bn in lows],
            "branches": stats.branch_comparison(ctx, a, b) if not ctx.restricted else [],
            "notes": ["Gross profit is an estimate from product cost prices.", "Expenses are those recorded for this date only."]
                     + (["No sales recorded for this date."] if k["transactions"] == 0 else [])}


QUESTIONS = {
    "top_products_month": "Which products sold the most this month?",
    "top_branch": "Which branch generated the highest revenue?",
    "restock": "Which products need restocking?",
    "low_sales": "Which products have low sales?",
    "today_sales": "What were today's sales?",
    "top_suppliers": "Which suppliers have the most purchases?",
}


def ask(ctx, qid: str) -> dict:
    if qid not in QUESTIONS:
        raise HTTPException(404, "Unsupported question")
    a, b = stats_range("this_month")
    if qid == "top_products_month":
        t = stats.product_performance(ctx, a, b)["top"][:5]
        ans = "; ".join(f"{x['name']} ({x['units']} units, {x['revenue']:,.0f})" for x in t) or "No sales this month yet."
        return _qa(qid, ans, t, "this month")
    if qid == "top_branch":
        if ctx.restricted:
            raise HTTPException(403, "Available to company-wide roles only")
        t = stats.branch_comparison(ctx, a, b)
        ans = f"{t[0]['branch']} with {t[0]['revenue']:,.0f}" if t and t[0]["revenue"] else "No sales this month yet."
        return _qa(qid, ans, t, "this month")
    if qid == "restock":
        t = reorder_suggestions(ctx)["items"][:8]
        ans = "; ".join(f"{x['name']} @ {x['branch']} (stock {x['stock']}, order {x['suggested_qty']})" for x in t) or "Nothing needs restocking right now."
        return _qa(qid, ans, t, "last 30 days of demand")
    if qid == "low_sales":
        t = stats.product_performance(ctx, a, b)["slow_moving"][:5]
        ans = "; ".join(f"{x['name']} ({x['units_sold']} sold, {x['in_stock']} in stock)" for x in t) or "No slow movers found."
        return _qa(qid, ans, t, "this month, in-stock products only")
    if qid == "today_sales":
        d = daily_summary(ctx)
        return _qa(qid, f"{d['total_sales']:,.0f} across {d['transactions']} transactions", d, "today")
    if not ctx.can("purchases:read"):
        raise HTTPException(403, "Permission denied")
    t = stats.supplier_overview(ctx, a, b)
    return _qa(qid, "; ".join(f"{x['name']} ({x['total']:,.0f})" for x in t) or "No purchases this month.", t, "this month")


def stats_range(name):
    from ..services.common import date_range
    return date_range(name)


def _qa(qid, answer, data, basis):
    return {"id": qid, "question": QUESTIONS[qid], "answer": answer, "basis": basis, "data": data}
