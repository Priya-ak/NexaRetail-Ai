"""Inventory + POS sales + returns endpoints."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from ..core.deps import Ctx, require
from .. import models as m, schemas as s
from ..services import pos
from ..services.audit import audit, notify
from ..services.common import D, date_range, get_owned, page, to_dict
from ..services.inventory import apply_movement, get_balance, reconcile

router = APIRouter()


# ---------------- inventory ----------------
def _status(qty: int, level: int) -> str:
    return "out" if qty <= 0 else ("low" if qty <= level else "ok")


@router.get("/inventory", tags=["inventory"])
def inventory(ctx: Ctx = Depends(require("inventory:read")), branch_id: int | None = None, q: str | None = None,
              category_id: int | None = None, stock_status: str | None = None, page_no: int = Query(1, alias="page"),
              page_size: int = 25):
    bid = ctx.resolve_branch(branch_id)
    level = func.coalesce(m.InventoryBalance.reorder_level, m.Product.min_stock)
    qy = (select(m.InventoryBalance, m.Product, m.Branch.name, level.label("level"))
          .join(m.Product, m.Product.id == m.InventoryBalance.product_id)
          .join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id)
          .where(m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active"))
    if bid:
        qy = qy.where(m.InventoryBalance.branch_id == bid)
    if category_id:
        qy = qy.where(m.Product.category_id == category_id)
    if q:
        qy = qy.where(m.Product.name.ilike(f"%{q}%") | m.Product.sku.ilike(f"%{q}%") | (m.Product.barcode == q))
    if stock_status == "out":
        qy = qy.where(m.InventoryBalance.quantity_on_hand <= 0)
    elif stock_status == "low":
        qy = qy.where(m.InventoryBalance.quantity_on_hand > 0, m.InventoryBalance.quantity_on_hand <= level)
    elif stock_status == "ok":
        qy = qy.where(m.InventoryBalance.quantity_on_hand > level)
    pg, size = max(1, page_no), min(200, max(1, page_size))
    total = ctx.db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    rows = ctx.db.execute(qy.order_by(m.Product.name, m.Branch.name).limit(size).offset((pg - 1) * size)).all()
    items = [{"balance_id": b.id, "product_id": p.id, "name": p.name, "sku": p.sku, "barcode": p.barcode, "branch_id": b.branch_id,
              "branch": bn, "quantity_on_hand": b.quantity_on_hand, "reserved_quantity": b.reserved_quantity,
              "available": b.quantity_on_hand - b.reserved_quantity, "reorder_level": lv, "cost_price": p.cost_price,
              "stock_value": p.cost_price * b.quantity_on_hand, "status": _status(b.quantity_on_hand, lv),
              "updated_at": b.updated_at} for b, p, bn, lv in rows]
    return {"items": items, "total": total, "page": pg, "page_size": size}


@router.get("/inventory/low-stock", tags=["inventory"])
def low_stock(ctx: Ctx = Depends(require("inventory:read")), branch_id: int | None = None):
    bid = ctx.resolve_branch(branch_id)
    level = func.coalesce(m.InventoryBalance.reorder_level, m.Product.min_stock)
    qy = (select(m.InventoryBalance, m.Product, m.Branch.name, level)
          .join(m.Product, m.Product.id == m.InventoryBalance.product_id).join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id)
          .where(m.InventoryBalance.business_id == ctx.business_id, m.Product.status == "active",
                 m.InventoryBalance.quantity_on_hand <= level))
    if bid:
        qy = qy.where(m.InventoryBalance.branch_id == bid)
    rows = ctx.db.execute(qy.order_by(m.InventoryBalance.quantity_on_hand).limit(500)).all()
    return [{"product_id": p.id, "name": p.name, "sku": p.sku, "branch_id": b.branch_id, "branch": bn,
             "quantity_on_hand": b.quantity_on_hand, "reorder_level": lv, "reorder_qty": p.reorder_qty,
             "status": _status(b.quantity_on_hand, lv)} for b, p, bn, lv in rows]


@router.get("/inventory/movements", tags=["inventory"])
def movements(ctx: Ctx = Depends(require("inventory:read")), branch_id: int | None = None, product_id: int | None = None,
              movement_type: str | None = None, start: date | None = None, end: date | None = None,
              page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = (select(m.StockMovement, m.Product.name, m.Product.sku, m.Branch.name, m.User.name)
          .join(m.Product, m.Product.id == m.StockMovement.product_id).join(m.Branch, m.Branch.id == m.StockMovement.branch_id)
          .outerjoin(m.User, m.User.id == m.StockMovement.user_id).where(m.StockMovement.business_id == ctx.business_id))
    bid = ctx.resolve_branch(branch_id)
    if bid:
        qy = qy.where(m.StockMovement.branch_id == bid)
    if product_id:
        qy = qy.where(m.StockMovement.product_id == product_id)
    if movement_type:
        qy = qy.where(m.StockMovement.movement_type == movement_type)
    if start:
        qy = qy.where(m.StockMovement.created_at >= date_range("custom", start, end or start)[0])
    if end:
        qy = qy.where(m.StockMovement.created_at < date_range("custom", start or end, end)[1])
    pg, size = max(1, page_no), min(200, max(1, page_size))
    total = ctx.db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    rows = ctx.db.execute(qy.order_by(m.StockMovement.id.desc()).limit(size).offset((pg - 1) * size)).all()
    return {"items": [{**to_dict(mv), "product": pn, "sku": sku, "branch": bn, "user": un} for mv, pn, sku, bn, un in rows],
            "total": total, "page": pg, "page_size": size}


@router.get("/inventory/valuation", tags=["inventory"])
def valuation(ctx: Ctx = Depends(require("inventory:read")), branch_id: int | None = None):
    bid = ctx.resolve_branch(branch_id)
    qy = (select(m.Branch.id, m.Branch.name, func.sum(m.InventoryBalance.quantity_on_hand),
                 func.sum(m.InventoryBalance.quantity_on_hand * m.Product.cost_price),
                 func.sum(m.InventoryBalance.quantity_on_hand * m.Product.selling_price))
          .join(m.InventoryBalance, m.InventoryBalance.branch_id == m.Branch.id)
          .join(m.Product, m.Product.id == m.InventoryBalance.product_id)
          .where(m.Branch.business_id == ctx.business_id).group_by(m.Branch.id, m.Branch.name))
    if bid:
        qy = qy.where(m.Branch.id == bid)
    rows = ctx.db.execute(qy).all()
    branches = [{"branch_id": a, "branch": b, "units": int(c or 0), "cost_value": v or 0, "retail_value": r or 0} for a, b, c, v, r in rows]
    return {"branches": branches, "total_units": sum(x["units"] for x in branches),
            "total_cost_value": sum(D(str(x["cost_value"])) for x in branches),
            "total_retail_value": sum(D(str(x["retail_value"])) for x in branches),
            "method": "quantity on hand x current product cost price"}


@router.get("/inventory/in-transit", tags=["inventory"])
def in_transit(ctx: Ctx = Depends(require("transfers:read"))):
    qy = (select(m.StockTransferItem, m.StockTransfer, m.Product.name)
          .join(m.StockTransfer, m.StockTransfer.id == m.StockTransferItem.transfer_id)
          .join(m.Product, m.Product.id == m.StockTransferItem.product_id)
          .where(m.StockTransfer.business_id == ctx.business_id, m.StockTransfer.status.in_(["dispatched", "partially_received"])))
    out = []
    for i, t, name in ctx.db.execute(qy):
        if ctx.restricted and ctx.branch_id not in (t.from_branch_id, t.to_branch_id):
            continue
        left = i.dispatched_qty - i.received_qty - i.written_off_qty
        if left > 0:
            out.append({"transfer_no": t.transfer_no, "product": name, "from_branch_id": t.from_branch_id,
                        "to_branch_id": t.to_branch_id, "in_transit": left})
    return out


@router.get("/inventory/reconcile", tags=["inventory"])
def reconcile_ep(ctx: Ctx = Depends(require("inventory:adjust"))):
    bad = reconcile(ctx.db, ctx.business_id)
    return {"consistent": not bad, "mismatches": bad}


@router.get("/inventory/adjustments", tags=["inventory"])
def list_adjustments(ctx: Ctx = Depends(require("inventory:read")), page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = select(m.StockAdjustment).where(m.StockAdjustment.business_id == ctx.business_id)
    qy = ctx.scope(qy, m.StockAdjustment.branch_id)
    return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, order=m.StockAdjustment.id.desc())


@router.post("/inventory/adjustments", status_code=201, tags=["inventory"])
def adjust(p: s.AdjustIn, ctx: Ctx = Depends(require("inventory:adjust"))):
    db = ctx.db
    ctx.check_branch(p.branch_id)
    get_owned(db, m.Branch, p.branch_id, ctx.business_id, "Branch")
    prod = get_owned(db, m.Product, p.product_id, ctx.business_id, "Product")
    bal = get_balance(db, ctx.business_id, p.branch_id, p.product_id)
    diff = p.counted_qty - bal.quantity_on_hand
    if diff == 0:
        raise HTTPException(422, "Counted quantity equals system quantity; nothing to adjust")
    if p.reason in ("damaged", "expired", "lost") and diff > 0:
        raise HTTPException(422, f"'{p.reason}' can only reduce stock")
    mtype = ("damage_wastage" if p.reason in ("damaged", "expired", "lost") else
             "correction" if p.reason in ("data_correction", "opening_balance") else
             "adjustment_increase" if diff > 0 else "adjustment_decrease")
    sys_qty = bal.quantity_on_hand
    mv = apply_movement(db, business_id=ctx.business_id, branch_id=p.branch_id, product_id=p.product_id, qty_change=diff,
                        movement_type=mtype, user_id=ctx.user.id, reference_type="stock_adjustment",
                        reason=f"{p.reason}: {p.notes or ''}".strip(": "), unit_cost=prod.cost_price,
                        allow_negative=ctx.settings.allow_negative_stock)
    adj = m.StockAdjustment(business_id=ctx.business_id, branch_id=p.branch_id, product_id=p.product_id, system_qty=sys_qty,
                            counted_qty=p.counted_qty, difference=diff, reason=p.reason, notes=p.notes, user_id=ctx.user.id,
                            movement_id=mv.id)
    db.add(adj)
    if abs(diff) >= 10:
        notify(db, ctx.business_id, "stock_adjustment", f"Stock adjusted: {prod.name}", f"{diff:+d} units ({p.reason})", "/inventory", p.branch_id)
    audit(ctx, "stock.adjust", "product", prod.id, {"diff": diff, "reason": p.reason, "branch": p.branch_id})
    db.commit()
    return {**to_dict(adj), "movement_id": mv.id}


@router.post("/inventory/opening-stock", status_code=201, tags=["inventory"])
def opening_stock(p: s.OpeningStockIn, ctx: Ctx = Depends(require("inventory:adjust"))):
    ctx.check_branch(p.branch_id)
    get_owned(ctx.db, m.Branch, p.branch_id, ctx.business_id, "Branch")
    prod = get_owned(ctx.db, m.Product, p.product_id, ctx.business_id, "Product")
    mv = apply_movement(ctx.db, business_id=ctx.business_id, branch_id=p.branch_id, product_id=p.product_id, qty_change=p.quantity,
                        movement_type="opening_stock", user_id=ctx.user.id, reason="Opening stock", unit_cost=prod.cost_price)
    audit(ctx, "stock.opening", "product", prod.id, {"qty": p.quantity})
    ctx.db.commit()
    return to_dict(mv)


@router.get("/inventory/{product_id}", tags=["inventory"])
def inventory_product(product_id: int, ctx: Ctx = Depends(require("inventory:read"))):
    prod = get_owned(ctx.db, m.Product, product_id, ctx.business_id, "Product")
    q = select(m.InventoryBalance, m.Branch.name).join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id).where(
        m.InventoryBalance.product_id == product_id)
    q = ctx.scope(q, m.InventoryBalance.branch_id)
    mq = select(m.StockMovement).where(m.StockMovement.product_id == product_id).order_by(m.StockMovement.id.desc()).limit(30)
    mq = ctx.scope(mq, m.StockMovement.branch_id)
    return {"product": to_dict(prod),
            "balances": [{"branch_id": b.branch_id, "branch": n, "quantity_on_hand": b.quantity_on_hand} for b, n in ctx.db.execute(q)],
            "recent_movements": [to_dict(x) for x in ctx.db.scalars(mq)]}


# ---------------- sales ----------------
def _sale_row(x: m.Sale, names: dict | None = None) -> dict:
    d = {k: getattr(x, k) for k in ("id", "invoice_no", "branch_id", "cashier_id", "customer_id", "sold_at", "subtotal",
                                   "discount_total", "tax_total", "grand_total", "amount_paid", "payment_status", "status")}
    if names:
        d.update(names)
    return d


@router.post("/sales", tags=["sales"])
def create_sale(p: s.SaleIn, response: Response, ctx: Ctx = Depends(require("sales:create"))):
    sale, dup = pos.checkout(ctx, p)
    response.status_code = 200 if dup else 201
    return {"duplicate": dup, "sale": _sale_row(sale), "receipt": pos.receipt(ctx.db, sale), "change_due": sale.change_due}


@router.get("/sales", tags=["sales"])
def list_sales(ctx: Ctx = Depends(require("sales:read")), branch_id: int | None = None, customer_id: int | None = None,
               cashier_id: int | None = None, q: str | None = None, status: str | None = None, rng: str | None = None,
               start: date | None = None, end: date | None = None, page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = (select(m.Sale, m.Branch.name, m.User.name, m.Customer.name).join(m.Branch, m.Branch.id == m.Sale.branch_id)
          .join(m.User, m.User.id == m.Sale.cashier_id).outerjoin(m.Customer, m.Customer.id == m.Sale.customer_id)
          .where(m.Sale.business_id == ctx.business_id))
    bid = ctx.resolve_branch(branch_id)
    if bid:
        qy = qy.where(m.Sale.branch_id == bid)
    if not ctx.can("sales:read_all"):  # cashiers only see their own transactions
        qy = qy.where(m.Sale.cashier_id == ctx.user.id)
    elif cashier_id:
        qy = qy.where(m.Sale.cashier_id == cashier_id)
    if customer_id:
        qy = qy.where(m.Sale.customer_id == customer_id)
    if q:
        qy = qy.where(m.Sale.invoice_no.ilike(f"%{q}%"))
    if status:
        qy = qy.where(m.Sale.status == status)
    if rng or start:
        a, b = date_range(rng or "custom", start, end or start)
        qy = qy.where(m.Sale.sold_at >= a, m.Sale.sold_at < b)
    pg, size = max(1, page_no), min(200, max(1, page_size))
    total = ctx.db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    rows = ctx.db.execute(qy.order_by(m.Sale.sold_at.desc(), m.Sale.id.desc()).limit(size).offset((pg - 1) * size)).all()
    return {"items": [_sale_row(x, {"branch": bn, "cashier": cn, "customer": cu or "Walk-in"}) for x, bn, cn, cu in rows],
            "total": total, "page": pg, "page_size": size}


def _own_sale(ctx: Ctx, id: int) -> m.Sale:
    sale = get_owned(ctx.db, m.Sale, id, ctx.business_id, "Sale")
    ctx.check_branch(sale.branch_id)
    if not ctx.can("sales:read_all") and sale.cashier_id != ctx.user.id:
        raise HTTPException(403, "You can only view your own transactions")
    return sale


@router.get("/sales/{id}", tags=["sales"])
def get_sale(id: int, ctx: Ctx = Depends(require("sales:read"))):
    sale = _own_sale(ctx, id)
    return {**_sale_row(sale), "items": [to_dict(i) for i in sale.items]}


@router.get("/sales/{id}/receipt", tags=["sales"])
def get_receipt(id: int, ctx: Ctx = Depends(require("sales:read"))):
    return pos.receipt(ctx.db, _own_sale(ctx, id))


@router.post("/sales/{id}/returns", status_code=201, tags=["returns"])
def create_return(id: int, p: s.ReturnIn, ctx: Ctx = Depends(require("returns:process"))):
    ret = pos.process_return(ctx, id, p)
    return {**to_dict(ret), "items": [to_dict(i) for i in ret.items]}


@router.get("/sales/{id}/returns", tags=["returns"])
def list_sale_returns(id: int, ctx: Ctx = Depends(require("sales:read"))):
    _own_sale(ctx, id)
    rets = ctx.db.scalars(select(m.SalesReturn).where(m.SalesReturn.sale_id == id).order_by(m.SalesReturn.id)).all()
    return [{**to_dict(r), "items": [to_dict(i) for i in r.items]} for r in rets]


@router.get("/returns", tags=["returns"])
def list_returns(ctx: Ctx = Depends(require("returns:process")), page_no: int = Query(1, alias="page"), page_size: int = 25):
    qy = select(m.SalesReturn).where(m.SalesReturn.business_id == ctx.business_id)
    qy = ctx.scope(qy, m.SalesReturn.branch_id)
    return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, order=m.SalesReturn.id.desc())
