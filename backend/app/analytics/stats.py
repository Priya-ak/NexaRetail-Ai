"""Database-backed analytics. All aggregation happens in SQL; Python only post-processes small result sets."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from sqlalchemy import func, select
from .. import models as m

D = Decimal
ZERO = D(0)


def dec(v) -> Decimal:
    return D(str(v)) if v is not None else ZERO


def sale_where(ctx, a: datetime, b: datetime, branch_id: int | None):
    w = [m.Sale.business_id == ctx.business_id, m.Sale.sold_at >= a, m.Sale.sold_at < b]
    bid = ctx.resolve_branch(branch_id)
    if bid:
        w.append(m.Sale.branch_id == bid)
    return w, bid


def fill_days(rows: dict, a: datetime, b: datetime, keys: tuple) -> list[dict]:
    out, d = [], a.date()
    while d < b.date():
        r = rows.get(str(d), {})
        out.append({"date": str(d), **{k: r.get(k, 0) for k in keys}})
        d += timedelta(days=1)
    return out


def sales_series(ctx, a, b, branch_id=None) -> list[dict]:
    w, _ = sale_where(ctx, a, b, branch_id)
    day = func.date(m.Sale.sold_at)
    rows = ctx.db.execute(select(day, func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0))
                          .where(*w).group_by(day)).all()
    return fill_days({str(d): {"transactions": c, "revenue": float(r)} for d, c, r in rows}, a, b, ("transactions", "revenue"))


def monthly_series(daily: list[dict]) -> list[dict]:
    acc: dict[str, dict] = {}
    for r in daily:
        k = acc.setdefault(r["date"][:7], {"month": r["date"][:7], "revenue": 0.0, "transactions": 0})
        k["revenue"] += r["revenue"]
        k["transactions"] += r["transactions"]
    return list(acc.values())


def product_performance(ctx, a, b, branch_id=None, limit=10) -> dict:
    w, bid = sale_where(ctx, a, b, branch_id)
    units, rev = func.sum(m.SaleItem.quantity), func.sum(m.SaleItem.taxable_value)
    base = (select(m.SaleItem.product_id.label("pid"), units.label("units"), rev.label("revenue"))
            .join(m.Sale, m.Sale.id == m.SaleItem.sale_id).where(*w).group_by(m.SaleItem.product_id).subquery())
    top = ctx.db.execute(select(m.Product.id, m.Product.name, m.Product.sku, base.c.units, base.c.revenue)
                         .join(base, base.c.pid == m.Product.id).order_by(base.c.revenue.desc()).limit(limit)).all()
    stock = select(m.InventoryBalance.product_id.label("pid"), func.sum(m.InventoryBalance.quantity_on_hand).label("qty")).where(
        m.InventoryBalance.business_id == ctx.business_id)
    if bid:
        stock = stock.where(m.InventoryBalance.branch_id == bid)
    stock = stock.group_by(m.InventoryBalance.product_id).subquery()
    slow = ctx.db.execute(select(m.Product.id, m.Product.name, m.Product.sku, func.coalesce(base.c.units, 0), stock.c.qty)
                          .join(stock, stock.c.pid == m.Product.id).outerjoin(base, base.c.pid == m.Product.id)
                          .where(m.Product.business_id == ctx.business_id, m.Product.status == "active", stock.c.qty > 0)
                          .order_by(func.coalesce(base.c.units, 0), stock.c.qty.desc()).limit(limit)).all()
    return {"top": [{"product_id": i, "name": n, "sku": s, "units": int(u), "revenue": float(r)} for i, n, s, u, r in top],
            "slow_moving": [{"product_id": i, "name": n, "sku": s, "units_sold": int(u), "in_stock": int(q)} for i, n, s, u, q in slow]}


def category_performance(ctx, a, b, branch_id=None) -> list[dict]:
    w, _ = sale_where(ctx, a, b, branch_id)
    rows = ctx.db.execute(select(func.coalesce(m.Category.name, "Uncategorised"), func.sum(m.SaleItem.quantity), func.sum(m.SaleItem.taxable_value))
                          .select_from(m.SaleItem).join(m.Sale, m.Sale.id == m.SaleItem.sale_id)
                          .join(m.Product, m.Product.id == m.SaleItem.product_id).outerjoin(m.Category, m.Category.id == m.Product.category_id)
                          .where(*w).group_by(m.Category.name).order_by(func.sum(m.SaleItem.taxable_value).desc())).all()
    total = sum(float(r) for _, _, r in rows) or 1
    return [{"category": n, "units": int(u), "revenue": float(r), "share_pct": round(float(r) / total * 100, 1)} for n, u, r in rows]


def branch_comparison(ctx, a, b) -> list[dict]:
    w, _ = sale_where(ctx, a, b, None)
    rows = ctx.db.execute(select(m.Branch.id, m.Branch.name, func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0))
                          .join(m.Sale, m.Sale.branch_id == m.Branch.id).where(*w).group_by(m.Branch.id, m.Branch.name)
                          .order_by(func.sum(m.Sale.grand_total).desc())).all()
    seen = {r[0] for r in rows}
    out = [{"branch_id": i, "branch": n, "transactions": c, "revenue": float(r),
            "avg_ticket": round(float(r) / c, 2) if c else 0} for i, n, c, r in rows]
    q = select(m.Branch).where(m.Branch.business_id == ctx.business_id, m.Branch.status == "active")
    q = ctx.scope(q, m.Branch.id)
    for br in ctx.db.scalars(q):
        if br.id not in seen:
            out.append({"branch_id": br.id, "branch": br.name, "transactions": 0, "revenue": 0.0, "avg_ticket": 0})
    return out


def cashier_performance(ctx, a, b, branch_id=None) -> list[dict]:
    w, _ = sale_where(ctx, a, b, branch_id)
    rows = ctx.db.execute(select(m.User.id, m.User.name, func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0))
                          .join(m.Sale, m.Sale.cashier_id == m.User.id).where(*w).group_by(m.User.id, m.User.name)
                          .order_by(func.sum(m.Sale.grand_total).desc())).all()
    return [{"user_id": i, "name": n, "transactions": c, "revenue": float(r)} for i, n, c, r in rows]


def inventory_status(ctx, branch_id=None) -> dict:
    bid = ctx.resolve_branch(branch_id)
    level = func.coalesce(m.InventoryBalance.reorder_level, m.Product.min_stock)
    q = (select(func.count(m.InventoryBalance.id), func.coalesce(func.sum(m.InventoryBalance.quantity_on_hand), 0),
                func.coalesce(func.sum(m.InventoryBalance.quantity_on_hand * m.Product.cost_price), 0),
                func.coalesce(func.sum(m.InventoryBalance.quantity_on_hand * m.Product.selling_price), 0),
                ).join(m.Product, m.Product.id == m.InventoryBalance.product_id)
         .where(m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active"))
    base = select(m.InventoryBalance.quantity_on_hand, level.label("lv")).join(
        m.Product, m.Product.id == m.InventoryBalance.product_id).where(
        m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active")
    if bid:
        q = q.where(m.InventoryBalance.branch_id == bid)
        base = base.where(m.InventoryBalance.branch_id == bid)
    _, units, cost, retail = ctx.db.execute(q).one()
    sub = base.subquery()
    out_n = ctx.db.scalar(select(func.count()).select_from(sub).where(sub.c.quantity_on_hand <= 0))
    low_n = ctx.db.scalar(select(func.count()).select_from(sub).where(sub.c.quantity_on_hand > 0, sub.c.quantity_on_hand <= sub.c.lv))
    ok_n = ctx.db.scalar(select(func.count()).select_from(sub).where(sub.c.quantity_on_hand > sub.c.lv))
    prods = ctx.db.scalar(select(func.count()).select_from(m.Product).where(m.Product.business_id == ctx.business_id, m.Product.status == "active"))
    return {"products": prods, "units": int(units), "stock_value": float(cost), "retail_value": float(retail),
            "low_stock": low_n, "out_of_stock": out_n, "healthy": ok_n,
            "chart": [{"name": "Healthy", "value": ok_n}, {"name": "Low", "value": low_n}, {"name": "Out", "value": out_n}]}


def profit(ctx, a, b, branch_id=None) -> dict:
    db = ctx.db
    w, bid = sale_where(ctx, a, b, branch_id)
    count, revenue, subtotal, tax = db.execute(select(func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0),
                                                      func.coalesce(func.sum(m.Sale.subtotal), 0), func.coalesce(func.sum(m.Sale.tax_total), 0)).where(*w)).one()
    cogs = db.scalar(select(func.coalesce(func.sum(m.SaleItem.quantity * m.SaleItem.unit_cost), 0)).join(m.Sale, m.Sale.id == m.SaleItem.sale_id).where(*w))
    rw = [m.SalesReturn.business_id == ctx.business_id, m.SalesReturn.created_at >= a, m.SalesReturn.created_at < b]
    ew = [m.Expense.business_id == ctx.business_id, m.Expense.expense_date >= a.date(), m.Expense.expense_date < b.date()]
    pw = [m.PurchaseOrder.business_id == ctx.business_id, m.PurchaseOrder.order_date >= a.date(), m.PurchaseOrder.order_date < b.date(),
          m.PurchaseOrder.status.in_(["approved", "partially_received", "received"])]
    if bid:
        rw.append(m.SalesReturn.branch_id == bid)
        ew.append(m.Expense.branch_id == bid)
        pw.append(m.PurchaseOrder.branch_id == bid)
    rcount, refunds = db.execute(select(func.count(m.SalesReturn.id), func.coalesce(func.sum(m.SalesReturn.refund_amount), 0)).where(*rw)).one()
    ret_net, restock_cost = db.execute(select(func.coalesce(func.sum(m.SalesReturnItem.net_refund), 0), func.coalesce(func.sum(m.SalesReturnItem.restocked_cost), 0))
                                       .join(m.SalesReturn, m.SalesReturn.id == m.SalesReturnItem.return_id).where(*rw)).one()
    expenses = db.scalar(select(func.coalesce(func.sum(m.Expense.amount), 0)).where(*ew))
    purchases = db.scalar(select(func.coalesce(func.sum(m.PurchaseOrder.total), 0)).where(*pw))
    net_sales = dec(subtotal) - dec(ret_net)
    gross = net_sales - (dec(cogs) - dec(restock_cost))
    return {"transactions": count, "revenue": float(revenue), "tax_collected": float(tax), "refunds": float(refunds),
            "returns_count": rcount, "net_sales_ex_tax": float(net_sales), "cogs": float(dec(cogs) - dec(restock_cost)),
            "gross_profit": float(gross), "expenses": float(expenses), "net_profit_estimate": float(gross - dec(expenses)),
            "purchases": float(purchases), "avg_ticket": round(float(revenue) / count, 2) if count else 0,
            "note": "Estimate: product cost price at time of sale; excludes salaries unless recorded as expenses. Revenue includes tax."}


def supplier_overview(ctx, a, b, limit=5) -> list[dict]:
    rows = ctx.db.execute(select(m.Supplier.id, m.Supplier.name, func.count(m.PurchaseOrder.id), func.coalesce(func.sum(m.PurchaseOrder.total), 0))
                          .join(m.PurchaseOrder, m.PurchaseOrder.supplier_id == m.Supplier.id)
                          .where(m.PurchaseOrder.business_id == ctx.business_id, m.PurchaseOrder.order_date >= a.date(),
                                 m.PurchaseOrder.order_date < b.date(), m.PurchaseOrder.status != "cancelled")
                          .group_by(m.Supplier.id, m.Supplier.name).order_by(func.sum(m.PurchaseOrder.total).desc()).limit(limit)).all()
    return [{"supplier_id": i, "name": n, "orders": c, "total": float(t)} for i, n, c, t in rows]


def simple_series(ctx, a, b, model, date_col, val_col, extra_where, is_date=False, branch_col=None, branch_id=None) -> list[dict]:
    bid = ctx.resolve_branch(branch_id)
    day = func.date(date_col)
    w = [model.business_id == ctx.business_id, date_col >= (a.date() if is_date else a), date_col < (b.date() if is_date else b), *extra_where]
    if bid and branch_col is not None:
        w.append(branch_col == bid)
    rows = ctx.db.execute(select(day, func.coalesce(func.sum(val_col), 0)).where(*w).group_by(day)).all()
    return fill_days({str(d): {"amount": float(v)} for d, v in rows}, a, b, ("amount",))


def purchase_trend(ctx, a, b, branch_id=None):
    return simple_series(ctx, a, b, m.PurchaseOrder, m.PurchaseOrder.order_date, m.PurchaseOrder.total,
                         [m.PurchaseOrder.status.in_(["approved", "partially_received", "received"])], True, m.PurchaseOrder.branch_id, branch_id)


def expense_trend(ctx, a, b, branch_id=None):
    return simple_series(ctx, a, b, m.Expense, m.Expense.expense_date, m.Expense.amount, [], True, m.Expense.branch_id, branch_id)


def return_trend(ctx, a, b, branch_id=None):
    return simple_series(ctx, a, b, m.SalesReturn, m.SalesReturn.created_at, m.SalesReturn.refund_amount, [], False, m.SalesReturn.branch_id, branch_id)


def recent_sales(ctx, branch_id=None, limit=8) -> list[dict]:
    bid = ctx.resolve_branch(branch_id)
    q = (select(m.Sale.id, m.Sale.invoice_no, m.Sale.sold_at, m.Sale.grand_total, m.Sale.payment_status, m.Branch.name)
         .join(m.Branch, m.Branch.id == m.Sale.branch_id).where(m.Sale.business_id == ctx.business_id))
    if bid:
        q = q.where(m.Sale.branch_id == bid)
    if not ctx.can("sales:read_all"):
        q = q.where(m.Sale.cashier_id == ctx.user.id)
    return [{"id": i, "invoice_no": n, "sold_at": t, "grand_total": float(g), "payment_status": p, "branch": bn}
            for i, n, t, g, p, bn in ctx.db.execute(q.order_by(m.Sale.id.desc()).limit(limit))]


def pending_counts(ctx, branch_id=None) -> dict:
    db = ctx.db
    bid = ctx.resolve_branch(branch_id)
    po = select(func.count()).select_from(m.PurchaseOrder).where(m.PurchaseOrder.business_id == ctx.business_id)
    tr = select(func.count()).select_from(m.StockTransfer).where(m.StockTransfer.business_id == ctx.business_id)
    if bid:
        po = po.where(m.PurchaseOrder.branch_id == bid)
        tr = tr.where((m.StockTransfer.from_branch_id == bid) | (m.StockTransfer.to_branch_id == bid))
    return {"pending_purchase_orders": db.scalar(po.where(m.PurchaseOrder.status.in_(["draft", "submitted"]))),
            "pending_receipts": db.scalar(po.where(m.PurchaseOrder.status.in_(["approved", "partially_received"]))),
            "pending_transfers": db.scalar(tr.where(m.StockTransfer.status.in_(["requested", "approved", "dispatched", "partially_received"])))}


def overview(ctx, a, b, branch_id=None) -> dict:
    daily = sales_series(ctx, a, b, branch_id)
    prod = product_performance(ctx, a, b, branch_id)
    return {"period": {"start": a.date().isoformat(), "end": (b - timedelta(days=1)).date().isoformat()},
            "kpis": profit(ctx, a, b, branch_id), "inventory": inventory_status(ctx, branch_id), "sales_trend": daily,
            "monthly": monthly_series(daily), "top_products": prod["top"], "slow_products": prod["slow_moving"],
            "categories": category_performance(ctx, a, b, branch_id),
            "branches": branch_comparison(ctx, a, b) if not ctx.restricted else [],
            "cashiers": cashier_performance(ctx, a, b, branch_id) if ctx.can("sales:read_all") else [],
            "suppliers": supplier_overview(ctx, a, b) if ctx.can("purchases:read") else [],
            "recent": recent_sales(ctx, branch_id), "pending": pending_counts(ctx, branch_id)}
