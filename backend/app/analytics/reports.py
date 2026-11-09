"""Report builders (SQL aggregation) + Excel export via openpyxl."""
import io
from datetime import date, datetime, timedelta
from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from .. import models as m
from . import stats

MAX_ROWS = 20000
GROUP_PERM = {"inventory": "reports:inventory", "sales": "sales:read_all", "finance": "reports:finance"}
REPORTS = {  # name: (title, group)
    "sales": ("Sales Report", "sales"), "daily_sales": ("Daily Sales Report", "sales"), "monthly_sales": ("Monthly Sales Report", "sales"),
    "branch_performance": ("Branch Performance Report", "sales"), "product_performance": ("Product Performance Report", "sales"),
    "category": ("Category Report", "sales"), "inventory": ("Inventory Report", "inventory"), "low_stock": ("Low Stock Report", "inventory"),
    "out_of_stock": ("Out of Stock Report", "inventory"), "stock_movements": ("Stock Movement Report", "inventory"),
    "stock_valuation": ("Stock Valuation Report", "inventory"), "purchases": ("Purchase Report", "inventory"),
    "suppliers": ("Supplier Report", "inventory"), "customers": ("Customer Report", "sales"), "returns": ("Returns Report", "sales"),
    "expenses": ("Expense Report", "finance"), "profit": ("Profit Estimate Report", "finance"),
    "employee_performance": ("Employee Performance Report", "sales"), "stock_transfers": ("Stock Transfer Report", "inventory"),
}


class R:  # result holder
    def __init__(self, headers, rows, money=(), totals=(), dates=()):
        self.headers, self.rows, self.money, self.totals, self.dates = headers, rows, set(money), set(totals), set(dates)


def _range(f):
    s = f.get("start") or date.today() - timedelta(days=29)
    e = f.get("end") or date.today()
    if s > e:
        raise HTTPException(422, "start must be before end")
    return datetime.combine(s, datetime.min.time()), datetime.combine(e + timedelta(days=1), datetime.min.time()), s, e


def _lvl():
    return func.coalesce(m.InventoryBalance.reorder_level, m.Product.min_stock)


def build(ctx, name: str, f: dict) -> tuple[str, R]:
    name = name.replace("-", "_")
    if name not in REPORTS:
        raise HTTPException(404, "Unknown report")
    title, group = REPORTS[name]
    if not (ctx.can("reports:read") and ctx.can(GROUP_PERM[group])):
        raise HTTPException(403, "Permission denied for this report")
    db, bid = ctx.db, ctx.resolve_branch(f.get("branch_id"))
    a, b, s, e = _range(f)
    biz = ctx.business_id
    cat, prod, sup = f.get("category_id"), f.get("product_id"), f.get("supplier_id")

    if name == "sales":
        w, _ = stats.sale_where(ctx, a, b, bid)
        q = (select(m.Sale.invoice_no, m.Sale.sold_at, m.Branch.name, m.User.name, func.coalesce(m.Customer.name, "Walk-in"), m.Sale.subtotal,
                    m.Sale.discount_total, m.Sale.tax_total, m.Sale.grand_total, m.Sale.amount_paid, m.Sale.payment_status)
             .join(m.Branch, m.Branch.id == m.Sale.branch_id).join(m.User, m.User.id == m.Sale.cashier_id)
             .outerjoin(m.Customer, m.Customer.id == m.Sale.customer_id).where(*w))
        if f.get("customer_id"):
            q = q.where(m.Sale.customer_id == f["customer_id"])
        rows = [list(r) for r in db.execute(q.order_by(m.Sale.sold_at).limit(MAX_ROWS))]
        return title, R(["Invoice", "Date", "Branch", "Cashier", "Customer", "Taxable Value", "Discount", "Tax", "Total", "Paid", "Status"],
                        rows, money=range(5, 10), totals=range(5, 10), dates=[1])
    if name == "daily_sales":
        d = stats.sales_series(ctx, a, b, bid)
        return title, R(["Date", "Transactions", "Revenue"], [[r["date"], r["transactions"], r["revenue"]] for r in d], money=[2], totals=[1, 2])
    if name == "monthly_sales":
        d = stats.monthly_series(stats.sales_series(ctx, a, b, bid))
        return title, R(["Month", "Transactions", "Revenue"], [[r["month"], r["transactions"], r["revenue"]] for r in d], money=[2], totals=[1, 2])
    if name == "branch_performance":
        d = stats.branch_comparison(ctx, a, b)
        return title, R(["Branch", "Transactions", "Revenue", "Average Ticket"], [[r["branch"], r["transactions"], r["revenue"], r["avg_ticket"]] for r in d],
                        money=[2, 3], totals=[1, 2])
    if name == "product_performance":
        w, _ = stats.sale_where(ctx, a, b, bid)
        q = (select(m.SaleItem.sku, m.SaleItem.name, func.coalesce(m.Category.name, "-"), func.sum(m.SaleItem.quantity), func.sum(m.SaleItem.taxable_value),
                    func.sum(m.SaleItem.quantity * m.SaleItem.unit_cost))
             .join(m.Sale, m.Sale.id == m.SaleItem.sale_id).join(m.Product, m.Product.id == m.SaleItem.product_id)
             .outerjoin(m.Category, m.Category.id == m.Product.category_id).where(*w))
        if cat:
            q = q.where(m.Product.category_id == cat)
        if prod:
            q = q.where(m.SaleItem.product_id == prod)
        rows = [[sk, n, c, int(u), float(r), float(co), float(r) - float(co)] for sk, n, c, u, r, co in
                db.execute(q.group_by(m.SaleItem.sku, m.SaleItem.name, m.Category.name).order_by(func.sum(m.SaleItem.taxable_value).desc()).limit(MAX_ROWS))]
        return title, R(["SKU", "Product", "Category", "Units Sold", "Revenue (ex tax)", "Cost", "Margin"], rows, money=[4, 5, 6], totals=[3, 4, 5, 6])
    if name == "category":
        d = stats.category_performance(ctx, a, b, bid)
        return title, R(["Category", "Units", "Revenue (ex tax)", "Share %"], [[r["category"], r["units"], r["revenue"], r["share_pct"]] for r in d],
                        money=[2], totals=[1, 2])
    if name in ("inventory", "low_stock", "out_of_stock"):
        q = (select(m.Product.sku, m.Product.name, func.coalesce(m.Category.name, "-"), m.Branch.name, m.InventoryBalance.quantity_on_hand, _lvl(),
                    m.Product.cost_price, m.InventoryBalance.quantity_on_hand * m.Product.cost_price)
             .join(m.InventoryBalance, m.InventoryBalance.product_id == m.Product.id).join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id)
             .outerjoin(m.Category, m.Category.id == m.Product.category_id)
             .where(m.Product.business_id == biz, m.Product.status == "active"))
        if bid:
            q = q.where(m.InventoryBalance.branch_id == bid)
        if cat:
            q = q.where(m.Product.category_id == cat)
        if prod:
            q = q.where(m.Product.id == prod)
        if name == "low_stock":
            q = q.where(m.InventoryBalance.quantity_on_hand <= _lvl())
        if name == "out_of_stock":
            q = q.where(m.InventoryBalance.quantity_on_hand <= 0)
        rows = [[a_, b_, c_, d_, int(e_), int(f_), float(g), float(h)] for a_, b_, c_, d_, e_, f_, g, h in db.execute(q.order_by(m.Product.name).limit(MAX_ROWS))]
        return title, R(["SKU", "Product", "Category", "Branch", "On Hand", "Reorder Level", "Unit Cost", "Stock Value"], rows, money=[6, 7], totals=[4, 7])
    if name == "stock_movements":
        q = (select(m.StockMovement.created_at, m.Branch.name, m.Product.sku, m.Product.name, m.StockMovement.movement_type, m.StockMovement.quantity_change,
                    m.StockMovement.balance_after, m.StockMovement.reference_type, m.StockMovement.reason, func.coalesce(m.User.name, "system"))
             .join(m.Branch, m.Branch.id == m.StockMovement.branch_id).join(m.Product, m.Product.id == m.StockMovement.product_id)
             .outerjoin(m.User, m.User.id == m.StockMovement.user_id)
             .where(m.StockMovement.business_id == biz, m.StockMovement.created_at >= a, m.StockMovement.created_at < b))
        if bid:
            q = q.where(m.StockMovement.branch_id == bid)
        if prod:
            q = q.where(m.StockMovement.product_id == prod)
        if cat:
            q = q.where(m.Product.category_id == cat)
        return title, R(["Date", "Branch", "SKU", "Product", "Type", "Change", "Balance After", "Reference", "Reason", "User"],
                        [list(r) for r in db.execute(q.order_by(m.StockMovement.id).limit(MAX_ROWS))], dates=[0])
    if name == "stock_valuation":
        q = (select(m.Branch.name, func.coalesce(m.Category.name, "-"), func.sum(m.InventoryBalance.quantity_on_hand),
                    func.sum(m.InventoryBalance.quantity_on_hand * m.Product.cost_price), func.sum(m.InventoryBalance.quantity_on_hand * m.Product.selling_price))
             .join(m.InventoryBalance, m.InventoryBalance.branch_id == m.Branch.id).join(m.Product, m.Product.id == m.InventoryBalance.product_id)
             .outerjoin(m.Category, m.Category.id == m.Product.category_id).where(m.Branch.business_id == biz))
        if bid:
            q = q.where(m.Branch.id == bid)
        rows = [[br, c, int(u), float(cv), float(rv)] for br, c, u, cv, rv in db.execute(q.group_by(m.Branch.name, m.Category.name).order_by(m.Branch.name))]
        return title, R(["Branch", "Category", "Units", "Cost Value", "Retail Value"], rows, money=[3, 4], totals=[2, 3, 4])
    if name == "purchases":
        q = (select(m.PurchaseOrder.po_number, m.PurchaseOrder.order_date, m.Supplier.name, m.Branch.name, m.PurchaseOrder.status, m.PurchaseOrder.subtotal,
                    m.PurchaseOrder.tax_total, m.PurchaseOrder.total)
             .join(m.Supplier, m.Supplier.id == m.PurchaseOrder.supplier_id).join(m.Branch, m.Branch.id == m.PurchaseOrder.branch_id)
             .where(m.PurchaseOrder.business_id == biz, m.PurchaseOrder.order_date >= s, m.PurchaseOrder.order_date <= e))
        if bid:
            q = q.where(m.PurchaseOrder.branch_id == bid)
        if sup:
            q = q.where(m.PurchaseOrder.supplier_id == sup)
        return title, R(["PO Number", "Date", "Supplier", "Branch", "Status", "Subtotal", "Tax", "Total"],
                        [list(r) for r in db.execute(q.order_by(m.PurchaseOrder.order_date).limit(MAX_ROWS))], money=[5, 6, 7], totals=[5, 6, 7], dates=[1])
    if name == "suppliers":
        billed = dict(db.execute(select(m.PurchaseOrder.supplier_id, func.sum(m.PurchaseOrder.total)).where(
            m.PurchaseOrder.business_id == biz, m.PurchaseOrder.status.in_(["approved", "partially_received", "received"])).group_by(m.PurchaseOrder.supplier_id)).all())
        paid = dict(db.execute(select(m.SupplierPayment.supplier_id, func.sum(m.SupplierPayment.amount)).where(m.SupplierPayment.business_id == biz)
                               .group_by(m.SupplierPayment.supplier_id)).all())
        rows = []
        for sp in db.scalars(select(m.Supplier).where(m.Supplier.business_id == biz).order_by(m.Supplier.name)):
            bl, pd = float(billed.get(sp.id, 0)), float(paid.get(sp.id, 0))
            rows.append([sp.code, sp.name, sp.phone or "", bl, pd, bl - pd])
        return title, R(["Code", "Supplier", "Phone", "Purchased", "Paid", "Outstanding"], rows, money=[3, 4, 5], totals=[3, 4, 5])
    if name == "customers":
        q = (select(m.Customer.code, m.Customer.name, m.Customer.phone, func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0),
                    func.coalesce(func.sum(m.Sale.grand_total - m.Sale.amount_paid), 0))
             .outerjoin(m.Sale, (m.Sale.customer_id == m.Customer.id) & (m.Sale.sold_at >= a) & (m.Sale.sold_at < b)
                        & ((m.Sale.branch_id == bid) if bid else True))
             .where(m.Customer.business_id == biz).group_by(m.Customer.id, m.Customer.code, m.Customer.name, m.Customer.phone).order_by(m.Customer.name))
        rows = [[c, n, p or "", cnt, float(t), float(o)] for c, n, p, cnt, t, o in db.execute(q.limit(MAX_ROWS))]
        return title, R(["Code", "Customer", "Phone", "Invoices", "Total Spent", "Outstanding"], rows, money=[4, 5], totals=[3, 4, 5])
    if name == "returns":
        q = (select(m.SalesReturn.return_no, m.SalesReturn.created_at, m.Sale.invoice_no, m.Branch.name, m.SalesReturn.reason, m.SalesReturn.refund_method, m.SalesReturn.refund_amount)
             .join(m.Sale, m.Sale.id == m.SalesReturn.sale_id).join(m.Branch, m.Branch.id == m.SalesReturn.branch_id)
             .where(m.SalesReturn.business_id == biz, m.SalesReturn.created_at >= a, m.SalesReturn.created_at < b))
        if bid:
            q = q.where(m.SalesReturn.branch_id == bid)
        return title, R(["Return", "Date", "Invoice", "Branch", "Reason", "Method", "Refund"], [list(r) for r in db.execute(q.order_by(m.SalesReturn.id).limit(MAX_ROWS))],
                        money=[6], totals=[6], dates=[1])
    if name == "expenses":
        q = (select(m.Expense.expense_date, func.coalesce(m.ExpenseCategory.name, "-"), func.coalesce(m.Branch.name, "All"), m.Expense.description,
                    m.Expense.payment_method, m.Expense.reference, m.Expense.amount)
             .outerjoin(m.ExpenseCategory, m.ExpenseCategory.id == m.Expense.category_id).outerjoin(m.Branch, m.Branch.id == m.Expense.branch_id)
             .where(m.Expense.business_id == biz, m.Expense.expense_date >= s, m.Expense.expense_date <= e))
        if bid:
            q = q.where(m.Expense.branch_id == bid)
        return title, R(["Date", "Category", "Branch", "Description", "Method", "Reference", "Amount"], [list(r) for r in db.execute(q.order_by(m.Expense.expense_date).limit(MAX_ROWS))],
                        money=[6], totals=[6], dates=[0])
    if name == "profit":
        k = stats.profit(ctx, a, b, bid)
        rows = [["Revenue (incl. tax)", k["revenue"]], ["Tax collected", k["tax_collected"]], ["Refunds", k["refunds"]], ["Net sales (ex tax)", k["net_sales_ex_tax"]],
                ["Cost of goods sold", k["cogs"]], ["Gross profit (estimate)", k["gross_profit"]], ["Expenses", k["expenses"]],
                ["Net profit (estimate)", k["net_profit_estimate"]], ["Purchases ordered (info)", k["purchases"]]]
        return title, R(["Metric", "Amount"], rows, money=[1])
    if name == "employee_performance":
        d = stats.cashier_performance(ctx, a, b, bid)
        return title, R(["Employee", "Transactions", "Revenue"], [[r["name"], r["transactions"], r["revenue"]] for r in d], money=[2], totals=[1, 2])
    if name == "stock_transfers":
        q = (select(m.StockTransfer, func.sum(m.StockTransferItem.quantity), func.sum(m.StockTransferItem.received_qty))
             .join(m.StockTransferItem, m.StockTransferItem.transfer_id == m.StockTransfer.id)
             .where(m.StockTransfer.business_id == biz, m.StockTransfer.created_at >= a, m.StockTransfer.created_at < b).group_by(m.StockTransfer.id))
        if ctx.restricted:
            q = q.where((m.StockTransfer.from_branch_id == ctx.branch_id) | (m.StockTransfer.to_branch_id == ctx.branch_id))
        names = {br.id: br.name for br in db.scalars(select(m.Branch).where(m.Branch.business_id == biz))}
        rows = [[t.transfer_no, t.created_at, names[t.from_branch_id], names[t.to_branch_id], t.status, int(qt), int(rc)] for t, qt, rc in db.execute(q.limit(MAX_ROWS))]
        return title, R(["Transfer", "Created", "From", "To", "Status", "Units", "Received"], rows, totals=[5, 6], dates=[1])
    raise HTTPException(404, "Unknown report")


def to_json(rows):
    return [[(v.isoformat() if isinstance(v, (datetime, date)) else float(v) if hasattr(v, "quantize") else v) for v in r] for r in rows]


def to_xlsx(ctx, title: str, res: R, f: dict) -> bytes:
    biz = ctx.db.get(m.Business, ctx.business_id)
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws["A1"] = f"{biz.name} - {title}"
    ws["A1"].font = Font(bold=True, size=14)
    s, e = f.get("start") or date.today() - timedelta(days=29), f.get("end") or date.today()
    ws["A2"] = f"Period: {s} to {e}   |   Generated: {datetime.now():%Y-%m-%d %H:%M}   |   Currency: {biz.currency}"
    ws["A2"].font = Font(italic=True, color="666666")
    hdr = PatternFill("solid", fgColor="1F3A5F")
    for c, h in enumerate(res.headers, 1):
        cell = ws.cell(row=4, column=c, value=h)
        cell.font, cell.fill, cell.alignment = Font(bold=True, color="FFFFFF"), hdr, Alignment(horizontal="center")
    r = 4
    for row in res.rows:
        r += 1
        for c, v in enumerate(row, 1):
            if hasattr(v, "quantize"):
                v = float(v)
            if isinstance(v, datetime) and v.tzinfo:
                v = v.replace(tzinfo=None)
            cell = ws.cell(row=r, column=c, value=v)
            if (c - 1) in res.money:
                cell.number_format = "#,##0.00"
            if (c - 1) in res.dates:
                cell.number_format = "yyyy-mm-dd hh:mm" if isinstance(v, datetime) else "yyyy-mm-dd"
    if res.totals and res.rows:
        r += 1
        ws.cell(row=r, column=1, value="TOTAL").font = Font(bold=True)
        for c in res.totals:
            col = get_column_letter(c + 1)
            cell = ws.cell(row=r, column=c + 1, value=f"=SUM({col}5:{col}{r - 1})")
            cell.font = Font(bold=True)
            if c in res.money:
                cell.number_format = "#,##0.00"
    for c, h in enumerate(res.headers, 1):
        width = max([len(str(h))] + [len(str(row[c - 1])) for row in res.rows[:200]]) + 3
        ws.column_dimensions[get_column_letter(c)].width = min(48, max(12, width))
    ws.freeze_panes = "A5"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
