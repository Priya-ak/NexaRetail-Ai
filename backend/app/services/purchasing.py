from datetime import datetime
from fastapi import HTTPException
from .. import models as m
from .audit import audit, notify
from .common import D, get_owned, next_no, q2
from .inventory import apply_movement

EDITABLE = {"draft"}


def _fill_items(db, bid: int, po: m.PurchaseOrder, items) -> None:
    po.items.clear()
    sub = disc = tax = D(0)
    seen = set()
    if not items:
        raise HTTPException(422, "Add at least one item")
    for it in items:
        prod = get_owned(db, m.Product, it.product_id, bid, "Product")
        if prod.id in seen:
            raise HTTPException(422, f"{prod.name} appears twice")
        seen.add(prod.id)
        cost = q2(it.unit_cost if it.unit_cost is not None else prod.cost_price)
        rate = D(str(it.tax_rate)) if it.tax_rate is not None else prod.tax_rate
        gross = q2(cost * it.quantity)
        d = q2(it.discount or 0)
        if d > gross:
            raise HTTPException(422, "Discount exceeds line amount")
        t = q2((gross - d) * rate / 100)
        po.items.append(m.PurchaseOrderItem(product_id=prod.id, quantity=it.quantity, unit_cost=cost, tax_rate=rate,
                                            discount=d, line_total=gross - d + t))
        sub += gross; disc += d; tax += t
    po.subtotal, po.discount_total, po.tax_total, po.total = sub, disc, tax, sub - disc + tax


def create_po(ctx, p) -> m.PurchaseOrder:
    db, bid = ctx.db, ctx.business_id
    ctx.check_branch(p.branch_id)
    sup = get_owned(db, m.Supplier, p.supplier_id, bid, "Supplier")
    br = get_owned(db, m.Branch, p.branch_id, bid, "Branch")
    po = m.PurchaseOrder(business_id=bid, po_number=next_no(db, m.PurchaseOrder, m.PurchaseOrder.po_number, bid, "PO"),
                         supplier_id=sup.id, branch_id=br.id, order_date=p.order_date or datetime.utcnow().date(),
                         expected_date=p.expected_date, notes=p.notes, status="draft", created_by=ctx.user.id)
    _fill_items(db, bid, po, p.items)
    db.add(po)
    audit(ctx, "po.create", "purchase_order", None, {"po": po.po_number})
    db.commit()
    return po


def update_po(ctx, po: m.PurchaseOrder, p) -> m.PurchaseOrder:
    if po.status not in EDITABLE:
        raise HTTPException(409, "Only draft purchase orders can be edited")
    ctx.check_branch(po.branch_id)
    po.supplier_id = get_owned(ctx.db, m.Supplier, p.supplier_id, ctx.business_id, "Supplier").id
    po.expected_date, po.notes = p.expected_date, p.notes
    if p.order_date:
        po.order_date = p.order_date
    _fill_items(ctx.db, ctx.business_id, po, p.items)
    audit(ctx, "po.update", "purchase_order", po.id)
    ctx.db.commit()
    return po


def transition(ctx, po: m.PurchaseOrder, action: str) -> m.PurchaseOrder:
    ctx.check_branch(po.branch_id)
    rules = {"submit": ({"draft"}, "submitted"), "approve": ({"submitted"}, "approved"),
             "cancel": ({"draft", "submitted", "approved"}, "cancelled")}
    allowed, new = rules[action]
    if po.status not in allowed:
        raise HTTPException(409, f"Cannot {action} a purchase order that is {po.status}")
    if action == "cancel" and any(i.received_qty for i in po.items):
        raise HTTPException(409, "Cannot cancel after goods were received")
    if action == "approve":
        po.approved_by = ctx.user.id
    po.status = new
    kind = {"submit": "po_submitted", "approve": "po_approved", "cancel": "po_cancelled"}[action]
    notify(ctx.db, ctx.business_id, kind, f"Purchase order {po.po_number} {new}", None, f"/purchases", po.branch_id)
    audit(ctx, f"po.{action}", "purchase_order", po.id)
    ctx.db.commit()
    return po


def receive(ctx, po: m.PurchaseOrder, p) -> m.GoodsReceipt:
    db, bid = ctx.db, ctx.business_id
    ctx.check_branch(po.branch_id)
    if po.status not in ("approved", "partially_received"):
        raise HTTPException(409, f"Cannot receive goods for a {po.status} purchase order")
    by_id = {i.id: i for i in po.items}
    gr = m.GoodsReceipt(business_id=bid, po_id=po.id, branch_id=po.branch_id, received_by=ctx.user.id, notes=p.notes,
                        grn_number=next_no(db, m.GoodsReceipt, m.GoodsReceipt.grn_number, bid, "GRN"))
    db.add(gr)
    db.flush()
    any_qty = False
    for it in p.items:
        poi = by_id.get(it.po_item_id)
        if not poi:
            raise HTTPException(422, "Item does not belong to this purchase order")
        total_in = it.received_qty + it.damaged_qty + it.missing_qty
        if total_in == 0:
            continue
        outstanding = poi.quantity - _resolved(db, poi)
        exception = False
        if total_in > outstanding:
            if not (p.allow_over_receipt and ctx.can("purchases:approve")):
                raise HTTPException(422, f"Receiving {total_in} exceeds outstanding {outstanding}; an authorised over-receipt is required")
            exception = True
        gr.items.append(m.GoodsReceiptItem(po_item_id=poi.id, product_id=poi.product_id, received_qty=it.received_qty,
                                           damaged_qty=it.damaged_qty, missing_qty=it.missing_qty, exception=exception))
        poi.received_qty += it.received_qty
        poi.damaged_qty += it.damaged_qty
        any_qty = True
        if it.received_qty > 0:  # only accepted (undamaged) units enter sellable stock
            apply_movement(db, business_id=bid, branch_id=po.branch_id, product_id=poi.product_id, qty_change=it.received_qty,
                           movement_type="purchase_receipt", user_id=ctx.user.id, reference_type="goods_receipt",
                           reference_id=gr.id, reason=f"{po.po_number} / {gr.grn_number}", unit_cost=poi.unit_cost)
    if not any_qty:
        raise HTTPException(422, "Enter at least one received, damaged or missing quantity")
    db.flush()
    po.status = "received" if all(_resolved(db, i) >= i.quantity for i in po.items) else "partially_received"
    notify(db, bid, "goods_received", f"Goods received for {po.po_number}", gr.grn_number, "/purchases", po.branch_id)
    audit(ctx, "po.receive", "goods_receipt", gr.id, {"po": po.po_number})
    db.commit()
    return gr


def _resolved(db, poi: m.PurchaseOrderItem) -> int:
    """Units resolved at receipt = accepted + damaged + missing (damaged/missing are claimed from the supplier separately)."""
    from sqlalchemy import func, select
    miss = db.scalar(select(func.coalesce(func.sum(m.GoodsReceiptItem.missing_qty), 0)).where(m.GoodsReceiptItem.po_item_id == poi.id))
    return poi.received_qty + poi.damaged_qty + int(miss or 0)
