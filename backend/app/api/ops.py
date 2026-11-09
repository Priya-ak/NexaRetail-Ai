"""Purchase orders, goods receipts, stock transfers, payments, expenses, notifications, audit, platform admin."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from ..core.deps import Ctx, get_ctx, require, require_super
from .. import models as m, schemas as s
from ..services import purchasing, transfers
from ..services.audit import audit
from ..services.common import D, date_range, get_owned, page, q2, to_dict

purchases = APIRouter()
xfers = APIRouter()
finance = APIRouter()
system = APIRouter()


# ---------------- purchase orders (also mounted at /purchases) ----------------
def _po(db, po: m.PurchaseOrder, detail: bool = False) -> dict:
    sup = db.get(m.Supplier, po.supplier_id)
    br = db.get(m.Branch, po.branch_id)
    paid = db.scalar(select(func.coalesce(func.sum(m.SupplierPayment.amount), 0)).where(m.SupplierPayment.po_id == po.id))
    d = {**to_dict(po), "supplier": sup.name, "branch": br.name, "paid": paid,
         "payment_status": "paid" if paid >= po.total and po.total > 0 else ("partial" if paid > 0 else "unpaid")}
    if detail:
        names = {p.id: (p.name, p.sku) for p in db.scalars(select(m.Product).where(m.Product.id.in_([i.product_id for i in po.items])))}
        d["items"] = [{**to_dict(i), "name": names[i.product_id][0], "sku": names[i.product_id][1],
                       "outstanding": i.quantity - i.received_qty - i.damaged_qty} for i in po.items]
        d["receipts"] = [{**to_dict(g), "items": [to_dict(x) for x in g.items]} for g in
                         db.scalars(select(m.GoodsReceipt).where(m.GoodsReceipt.po_id == po.id).order_by(m.GoodsReceipt.id))]
        d["payments"] = [to_dict(x) for x in db.scalars(select(m.SupplierPayment).where(m.SupplierPayment.po_id == po.id))]
    return d


@purchases.get("")
def list_po(ctx: Ctx = Depends(require("purchases:read")), status: str | None = None, supplier_id: int | None = None,
            branch_id: int | None = None, page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = select(m.PurchaseOrder).where(m.PurchaseOrder.business_id == ctx.business_id)
    qy = ctx.scope(qy, m.PurchaseOrder.branch_id)
    if status:
        qy = qy.where(m.PurchaseOrder.status == status)
    if supplier_id:
        qy = qy.where(m.PurchaseOrder.supplier_id == supplier_id)
    if branch_id:
        qy = qy.where(m.PurchaseOrder.branch_id == ctx.resolve_branch(branch_id))
    return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, serializer=lambda x: _po(ctx.db, x), order=m.PurchaseOrder.id.desc())


@purchases.post("", status_code=201)
def create_po(p: s.POIn, ctx: Ctx = Depends(require("purchases:write"))):
    return _po(ctx.db, purchasing.create_po(ctx, p), True)


def _get_po(ctx, id) -> m.PurchaseOrder:
    po = get_owned(ctx.db, m.PurchaseOrder, id, ctx.business_id, "Purchase order")
    ctx.check_branch(po.branch_id)
    return po


@purchases.get("/{id}")
def get_po(id: int, ctx: Ctx = Depends(require("purchases:read"))):
    return _po(ctx.db, _get_po(ctx, id), True)


@purchases.put("/{id}")
def put_po(id: int, p: s.POIn, ctx: Ctx = Depends(require("purchases:write"))):
    return _po(ctx.db, purchasing.update_po(ctx, _get_po(ctx, id), p), True)


@purchases.post("/{id}/submit")
def submit_po(id: int, ctx: Ctx = Depends(require("purchases:write"))):
    return _po(ctx.db, purchasing.transition(ctx, _get_po(ctx, id), "submit"), True)


@purchases.post("/{id}/approve")
def approve_po(id: int, ctx: Ctx = Depends(require("purchases:approve"))):
    return _po(ctx.db, purchasing.transition(ctx, _get_po(ctx, id), "approve"), True)


@purchases.post("/{id}/cancel")
def cancel_po(id: int, ctx: Ctx = Depends(require("purchases:write"))):
    return _po(ctx.db, purchasing.transition(ctx, _get_po(ctx, id), "cancel"), True)


@purchases.post("/{id}/receive", status_code=201)
def receive_po(id: int, p: s.ReceiveIn, ctx: Ctx = Depends(require("purchases:receive"))):
    po = _get_po(ctx, id)
    gr = purchasing.receive(ctx, po, p)
    return {"receipt": {**to_dict(gr), "items": [to_dict(x) for x in gr.items]}, "purchase_order": _po(ctx.db, po, True)}


# ---------------- stock transfers ----------------
def _tget(ctx, id) -> m.StockTransfer:
    t = get_owned(ctx.db, m.StockTransfer, id, ctx.business_id, "Transfer")
    if ctx.restricted and ctx.branch_id not in (t.from_branch_id, t.to_branch_id):
        raise HTTPException(403, "You do not have access to this transfer")
    return t


@xfers.get("")
def list_transfers(ctx: Ctx = Depends(require("transfers:read")), status: str | None = None, page_no: int = Query(1, alias="page"),
                   page_size: int = 25):
    qy = select(m.StockTransfer).where(m.StockTransfer.business_id == ctx.business_id)
    if ctx.restricted:
        qy = qy.where((m.StockTransfer.from_branch_id == ctx.branch_id) | (m.StockTransfer.to_branch_id == ctx.branch_id))
    if status:
        qy = qy.where(m.StockTransfer.status == status)
    return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, serializer=transfers.serialize, order=m.StockTransfer.id.desc())


@xfers.post("", status_code=201)
def create_transfer(p: s.TransferIn, ctx: Ctx = Depends(require("transfers:write"))):
    return transfers.serialize(transfers.create(ctx, p))


@xfers.get("/{id}")
def get_transfer(id: int, ctx: Ctx = Depends(require("transfers:read"))):
    return transfers.serialize(_tget(ctx, id))


@xfers.post("/{id}/approve")
def approve_transfer(id: int, ctx: Ctx = Depends(require("transfers:approve"))):
    return transfers.serialize(transfers.approve(ctx, _tget(ctx, id)))


@xfers.post("/{id}/reject")
def reject_transfer(id: int, ctx: Ctx = Depends(require("transfers:approve"))):
    return transfers.serialize(transfers.reject(ctx, _tget(ctx, id)))


@xfers.post("/{id}/cancel")
def cancel_transfer(id: int, ctx: Ctx = Depends(require("transfers:write"))):
    return transfers.serialize(transfers.reject(ctx, _tget(ctx, id), cancel=True))


@xfers.post("/{id}/dispatch")
def dispatch_transfer(id: int, ctx: Ctx = Depends(require("transfers:approve"))):
    return transfers.serialize(transfers.dispatch(ctx, _tget(ctx, id)))


@xfers.post("/{id}/receive")
def receive_transfer(id: int, p: s.TransferRecvIn, ctx: Ctx = Depends(require("transfers:write"))):
    return transfers.serialize(transfers.receive(ctx, _tget(ctx, id), p))


class WriteOffIn(s.Base):
    reason: str = s.Field(min_length=3, max_length=200)


@xfers.post("/{id}/write-off")
def write_off_transfer(id: int, p: WriteOffIn, ctx: Ctx = Depends(require("transfers:approve"))):
    return transfers.serialize(transfers.write_off(ctx, _tget(ctx, id), p.reason))


# ---------------- payments ----------------
class PaymentIn(s.Base):
    sale_id: int
    method: str
    amount: s.Decimal = s.Field(gt=0)
    reference: str | None = None


@finance.get("/payments")
def list_payments(ctx: Ctx = Depends(require("payments:read")), branch_id: int | None = None, direction: str | None = None,
                  method: str | None = None, rng: str | None = None, page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = select(m.Payment).where(m.Payment.business_id == ctx.business_id)
    qy = ctx.scope(qy, m.Payment.branch_id)
    if branch_id:
        qy = qy.where(m.Payment.branch_id == ctx.resolve_branch(branch_id))
    if direction:
        qy = qy.where(m.Payment.direction == direction)
    if method:
        qy = qy.where(m.Payment.method == method)
    if rng:
        a, b = date_range(rng)
        qy = qy.where(m.Payment.created_at >= a, m.Payment.created_at < b)
    return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, order=m.Payment.id.desc())


@finance.post("/payments", status_code=201)
def settle_credit(p: PaymentIn, ctx: Ctx = Depends(require("payments:write"))):
    """Record a customer payment (confirmed externally) against an unpaid / partially paid invoice."""
    sale = get_owned(ctx.db, m.Sale, p.sale_id, ctx.business_id, "Sale")
    ctx.check_branch(sale.branch_id)
    if p.method not in ("cash", "card", "upi", "bank_transfer"):
        raise HTTPException(422, "Unsupported payment method")
    due = sale.grand_total - sale.amount_paid
    amt = q2(p.amount)
    if amt > due:
        raise HTTPException(422, f"Payment exceeds the balance due ({due})")
    pay = m.Payment(business_id=ctx.business_id, branch_id=sale.branch_id, sale_id=sale.id, direction="in", method=p.method,
                    amount=amt, reference=p.reference, created_by=ctx.user.id)
    ctx.db.add(pay)
    sale.amount_paid += amt
    sale.payment_status = "paid" if sale.amount_paid >= sale.grand_total else "partial"
    audit(ctx, "payment.record", "sale", sale.id, {"amount": str(amt)})
    ctx.db.commit()
    return to_dict(pay)


@finance.get("/payments/{id}")
def get_payment(id: int, ctx: Ctx = Depends(require("payments:read"))):
    p = get_owned(ctx.db, m.Payment, id, ctx.business_id, "Payment")
    ctx.check_branch(p.branch_id)
    return to_dict(p)


@finance.get("/supplier-payments")
def list_supplier_payments(ctx: Ctx = Depends(require("payments:read")), supplier_id: int | None = None):
    qy = select(m.SupplierPayment).where(m.SupplierPayment.business_id == ctx.business_id).order_by(m.SupplierPayment.id.desc()).limit(200)
    if supplier_id:
        qy = qy.where(m.SupplierPayment.supplier_id == supplier_id)
    return [to_dict(x) for x in ctx.db.scalars(qy)]


@finance.post("/supplier-payments", status_code=201)
def pay_supplier(p: s.SupplierPayIn, ctx: Ctx = Depends(require("payments:write"))):
    sup = get_owned(ctx.db, m.Supplier, p.supplier_id, ctx.business_id, "Supplier")
    if p.po_id:
        po = get_owned(ctx.db, m.PurchaseOrder, p.po_id, ctx.business_id, "Purchase order")
        if po.supplier_id != sup.id:
            raise HTTPException(422, "Purchase order belongs to another supplier")
        if po.status not in ("approved", "partially_received", "received"):
            raise HTTPException(409, "Purchase order is not approved yet")
    pay = m.SupplierPayment(business_id=ctx.business_id, created_by=ctx.user.id, **{k: v for k, v in p.model_dump().items() if k != "paid_on"},
                            paid_on=p.paid_on or date.today())
    ctx.db.add(pay)
    audit(ctx, "supplier_payment.record", "supplier", sup.id, {"amount": str(p.amount)})
    ctx.db.commit()
    return to_dict(pay)


# ---------------- expenses ----------------
def _exp_cat(ctx, p: s.ExpenseIn):
    if p.category_id:
        return get_owned(ctx.db, m.ExpenseCategory, p.category_id, ctx.business_id, "Category").id
    if p.category_name:
        c = ctx.db.scalars(select(m.ExpenseCategory).where(m.ExpenseCategory.business_id == ctx.business_id,
                                                           m.ExpenseCategory.name == p.category_name)).first()
        if not c:
            c = m.ExpenseCategory(business_id=ctx.business_id, name=p.category_name)
            ctx.db.add(c)
            ctx.db.flush()
        return c.id
    return None


@finance.get("/expense-categories")
def exp_cats(ctx: Ctx = Depends(require("expenses:read"))):
    return [to_dict(c) for c in ctx.db.scalars(select(m.ExpenseCategory).where(m.ExpenseCategory.business_id == ctx.business_id).order_by(m.ExpenseCategory.name))]


@finance.get("/expenses")
def list_expenses(ctx: Ctx = Depends(require("expenses:read")), branch_id: int | None = None, category_id: int | None = None,
                  rng: str | None = None, start: date | None = None, end: date | None = None,
                  page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = (select(m.Expense, m.ExpenseCategory.name).outerjoin(m.ExpenseCategory, m.ExpenseCategory.id == m.Expense.category_id)
          .where(m.Expense.business_id == ctx.business_id))
    if ctx.restricted:
        qy = qy.where(m.Expense.branch_id == ctx.branch_id)
    elif branch_id:
        qy = qy.where(m.Expense.branch_id == branch_id)
    if category_id:
        qy = qy.where(m.Expense.category_id == category_id)
    if rng or start:
        a, b = date_range(rng or "custom", start, end or start)
        qy = qy.where(m.Expense.expense_date >= a.date(), m.Expense.expense_date < b.date())
    pg, size = max(1, page_no), min(200, max(1, page_size))
    total = ctx.db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    sq = qy.order_by(None).with_only_columns(m.Expense.id, m.Expense.amount).subquery()
    amount = ctx.db.scalar(select(func.coalesce(func.sum(sq.c.amount), 0)))
    rows = ctx.db.execute(qy.order_by(m.Expense.expense_date.desc(), m.Expense.id.desc()).limit(size).offset((pg - 1) * size)).all()
    return {"items": [{**to_dict(e), "category": c} for e, c in rows], "total": total, "total_amount": amount, "page": pg, "page_size": size}


@finance.post("/expenses", status_code=201)
def create_expense(p: s.ExpenseIn, ctx: Ctx = Depends(require("expenses:write"))):
    bid = ctx.resolve_branch(p.branch_id) if (p.branch_id or ctx.restricted) else None
    if bid:
        get_owned(ctx.db, m.Branch, bid, ctx.business_id, "Branch")
    e = m.Expense(business_id=ctx.business_id, category_id=_exp_cat(ctx, p), branch_id=bid, description=p.description,
                  amount=q2(p.amount), expense_date=p.expense_date or date.today(), payment_method=p.payment_method,
                  reference=p.reference, notes=p.notes, created_by=ctx.user.id)
    ctx.db.add(e)
    audit(ctx, "expense.create", "expense", None, {"amount": str(p.amount)})
    ctx.db.commit()
    return to_dict(e)


def _exp(ctx, id):
    e = get_owned(ctx.db, m.Expense, id, ctx.business_id, "Expense")
    ctx.check_branch(e.branch_id) if ctx.restricted else None
    return e


@finance.put("/expenses/{id}")
def put_expense(id: int, p: s.ExpenseIn, ctx: Ctx = Depends(require("expenses:write"))):
    e = _exp(ctx, id)
    e.category_id, e.description, e.amount = _exp_cat(ctx, p), p.description, q2(p.amount)
    e.expense_date, e.payment_method, e.reference, e.notes = p.expense_date or e.expense_date, p.payment_method, p.reference, p.notes
    if p.branch_id:
        e.branch_id = ctx.resolve_branch(p.branch_id)
    audit(ctx, "expense.update", "expense", id)
    ctx.db.commit()
    return to_dict(e)


@finance.delete("/expenses/{id}")
def del_expense(id: int, ctx: Ctx = Depends(require("expenses:write"))):
    e = _exp(ctx, id)
    audit(ctx, "expense.delete", "expense", id, {"amount": str(e.amount), "description": e.description})
    ctx.db.delete(e)
    ctx.db.commit()
    return {"ok": True}


# ---------------- notifications / audit ----------------
@system.get("/notifications")
def notifications(ctx: Ctx = Depends(require("notifications:read")), unread: bool = False, limit: int = 50):
    """Read state is per user (notification_reads)."""
    read_ids = select(m.NotificationRead.notification_id).where(m.NotificationRead.user_id == ctx.user.id)
    qy = select(m.Notification).where(m.Notification.business_id == ctx.business_id)
    if ctx.restricted:
        qy = qy.where((m.Notification.branch_id == ctx.branch_id) | (m.Notification.branch_id.is_(None)))
    unread_q = qy.where(m.Notification.id.not_in(read_ids))
    items = ctx.db.scalars((unread_q if unread else qy).order_by(m.Notification.id.desc()).limit(min(limit, 200))).all()
    read = set(ctx.db.scalars(select(m.NotificationRead.notification_id).where(
        m.NotificationRead.user_id == ctx.user.id, m.NotificationRead.notification_id.in_([n.id for n in items] or [0]))))
    n_unread = ctx.db.scalar(select(func.count()).select_from(unread_q.order_by(None).subquery()))
    return {"items": [{**to_dict(n), "is_read": n.id in read} for n in items], "unread": n_unread}


def _mark(ctx: Ctx, ids) -> None:
    have = set(ctx.db.scalars(select(m.NotificationRead.notification_id).where(m.NotificationRead.user_id == ctx.user.id)))
    for i in ids:
        if i not in have:
            ctx.db.add(m.NotificationRead(notification_id=i, user_id=ctx.user.id))
    ctx.db.commit()


@system.post("/notifications/read-all")
def read_all(ctx: Ctx = Depends(require("notifications:read"))):
    qy = select(m.Notification.id).where(m.Notification.business_id == ctx.business_id)
    if ctx.restricted:
        qy = qy.where((m.Notification.branch_id == ctx.branch_id) | (m.Notification.branch_id.is_(None)))
    _mark(ctx, list(ctx.db.scalars(qy)))
    return {"ok": True}


@system.post("/notifications/{id}/read")
def read_one(id: int, ctx: Ctx = Depends(require("notifications:read"))):
    n = get_owned(ctx.db, m.Notification, id, ctx.business_id, "Notification")
    if ctx.restricted and n.branch_id not in (None, ctx.branch_id):
        raise HTTPException(403, "Not your branch")
    _mark(ctx, [n.id])
    return {**to_dict(n), "is_read": True}


@system.get("/audit-logs")
def audit_logs(ctx: Ctx = Depends(require("audit:read")), action: str | None = None, page_no: int = Query(1, alias="page"), page_size: int = 50):
    qy = (select(m.AuditLog, m.User.name).outerjoin(m.User, m.User.id == m.AuditLog.user_id).where(m.AuditLog.business_id == ctx.business_id))
    if action:
        qy = qy.where(m.AuditLog.action.ilike(f"{action}%"))
    pg, size = max(1, page_no), min(200, page_size)
    total = ctx.db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    rows = ctx.db.execute(qy.order_by(m.AuditLog.id.desc()).limit(size).offset((pg - 1) * size)).all()
    return {"items": [{**to_dict(a), "user": u} for a, u in rows], "total": total, "page": pg, "page_size": size}


# ---------------- platform admin (super admin) ----------------
@system.get("/admin/overview")
def admin_overview(ctx: Ctx = Depends(require_super)):
    db = ctx.db
    cnt = lambda model, *w: db.scalar(select(func.count()).select_from(model).where(*w))
    from datetime import datetime, timedelta
    since = datetime.utcnow() - timedelta(days=30)
    regs = db.execute(select(func.date(m.Business.created_at), func.count()).where(m.Business.created_at >= since)
                      .group_by(func.date(m.Business.created_at)).order_by(func.date(m.Business.created_at))).all()
    # Only platform-level counts: no tenant financial data is read here.
    return {"businesses": cnt(m.Business), "active_businesses": cnt(m.Business, m.Business.status == "active"),
            "branches": cnt(m.Branch), "users": cnt(m.User), "active_users": cnt(m.User, m.User.is_active.is_(True)),
            "products": cnt(m.Product), "transactions_30d": cnt(m.Sale, m.Sale.sold_at >= since),
            "registrations_30d": [{"date": str(d), "count": c} for d, c in regs],
            "system": {"status": "ok", "database": db.bind.dialect.name}}


@system.get("/admin/businesses")
def admin_businesses(ctx: Ctx = Depends(require_super)):
    db = ctx.db
    out = []
    for b in db.scalars(select(m.Business).order_by(m.Business.id)):
        out.append({"id": b.id, "name": b.name, "business_type": b.business_type, "status": b.status, "is_demo": b.is_demo,
                    "created_at": b.created_at,
                    "branches": db.scalar(select(func.count()).select_from(m.Branch).where(m.Branch.business_id == b.id)),
                    "users": db.scalar(select(func.count()).select_from(m.Membership).where(m.Membership.business_id == b.id))})
    return out


class StatusIn(s.Base):
    status: str = s.Field(pattern="^(active|inactive)$")


@system.put("/admin/businesses/{id}/status")
def admin_status(id: int, p: StatusIn, ctx: Ctx = Depends(require_super)):
    b = ctx.db.get(m.Business, id)
    if not b:
        raise HTTPException(404, "Business not found")
    b.status = p.status
    ctx.db.add(m.AuditLog(business_id=id, user_id=ctx.user.id, action=f"admin.business.{p.status}", entity="business", entity_id=id))
    ctx.db.commit()
    return {"id": id, "status": b.status}
