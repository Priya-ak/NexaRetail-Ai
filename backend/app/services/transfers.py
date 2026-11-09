"""Branch stock transfers. Source stock leaves at dispatch (stock_out), destination gains only on receipt (stock_in).
In-transit quantity = dispatched_qty - received_qty on dispatched / partially_received transfers."""
from datetime import datetime
from fastapi import HTTPException
from .. import models as m
from .audit import audit, notify
from .common import get_owned, next_no
from .inventory import apply_movement, get_balance


def create(ctx, p) -> m.StockTransfer:
    db, bid = ctx.db, ctx.business_id
    if p.from_branch_id == p.to_branch_id:
        raise HTTPException(422, "Source and destination must differ")
    if ctx.restricted and ctx.branch_id not in (p.from_branch_id, p.to_branch_id):
        raise HTTPException(403, "You can only request transfers involving your branch")
    src = get_owned(db, m.Branch, p.from_branch_id, bid, "Source branch")
    dst = get_owned(db, m.Branch, p.to_branch_id, bid, "Destination branch")
    if "active" != src.status or dst.status != "active":
        raise HTTPException(409, "Both branches must be active")
    if not p.items:
        raise HTTPException(422, "Add at least one product")
    t = m.StockTransfer(business_id=bid, from_branch_id=src.id, to_branch_id=dst.id, status="requested", notes=p.notes,
                        requested_by=ctx.user.id,
                        transfer_no=next_no(db, m.StockTransfer, m.StockTransfer.transfer_no, bid, "TRF"))
    seen = set()
    for it in p.items:
        prod = get_owned(db, m.Product, it.product_id, bid, "Product")
        if prod.id in seen:
            raise HTTPException(422, f"{prod.name} appears twice")
        seen.add(prod.id)
        bal = get_balance(db, bid, src.id, prod.id, create=False)
        if (bal.quantity_on_hand if bal else 0) < it.quantity:
            raise HTTPException(409, f"Insufficient stock of {prod.name} at {src.name}")
        t.items.append(m.StockTransferItem(product_id=prod.id, quantity=it.quantity))
    db.add(t)
    db.flush()
    notify(db, bid, "transfer_requested", f"Transfer {t.transfer_no} requested", f"{src.name} → {dst.name}", "/transfers", src.id)
    audit(ctx, "transfer.create", "stock_transfer", t.id)
    db.commit()
    return t


def _expect(t, *states):
    if t.status not in states:
        raise HTTPException(409, f"Transfer is {t.status}; expected {' or '.join(states)}")


def approve(ctx, t):
    ctx.check_branch(t.from_branch_id)
    _expect(t, "requested")
    t.status, t.approved_by = "approved", ctx.user.id
    audit(ctx, "transfer.approve", "stock_transfer", t.id)
    ctx.db.commit()
    return t


def reject(ctx, t, cancel: bool = False):
    ctx.check_branch(t.from_branch_id)
    _expect(t, "requested", "approved") if cancel else _expect(t, "requested")
    t.status = "cancelled" if cancel else "rejected"
    audit(ctx, f"transfer.{t.status}", "stock_transfer", t.id)
    ctx.db.commit()
    return t


def dispatch(ctx, t):
    db, bid = ctx.db, ctx.business_id
    ctx.check_branch(t.from_branch_id)
    _expect(t, "approved")
    for i in t.items:
        apply_movement(db, business_id=bid, branch_id=t.from_branch_id, product_id=i.product_id, qty_change=-i.quantity,
                       movement_type="transfer_out", user_id=ctx.user.id, reference_type="stock_transfer",
                       reference_id=t.id, reason=t.transfer_no, allow_negative=False)
        i.dispatched_qty = i.quantity
    t.status, t.dispatched_at = "dispatched", datetime.utcnow()
    notify(db, bid, "transfer_dispatched", f"Transfer {t.transfer_no} dispatched", None, "/transfers", t.to_branch_id)
    audit(ctx, "transfer.dispatch", "stock_transfer", t.id)
    db.commit()
    return t


def receive(ctx, t, p):
    db, bid = ctx.db, ctx.business_id
    ctx.check_branch(t.to_branch_id)
    _expect(t, "dispatched", "partially_received")
    by_id = {i.id: i for i in t.items}
    got = False
    for it in p.items:
        row = by_id.get(it.item_id)
        if not row:
            raise HTTPException(422, "Item does not belong to this transfer")
        if it.received_qty < 0 or it.received_qty > row.dispatched_qty - row.received_qty - row.written_off_qty:
            raise HTTPException(422, "Received quantity exceeds the quantity still in transit")
        if it.received_qty == 0:
            continue
        got = True
        row.received_qty += it.received_qty
        apply_movement(db, business_id=bid, branch_id=t.to_branch_id, product_id=row.product_id, qty_change=it.received_qty,
                       movement_type="transfer_in", user_id=ctx.user.id, reference_type="stock_transfer",
                       reference_id=t.id, reason=t.transfer_no)
    if not got:
        raise HTTPException(422, "Enter a received quantity")
    done = all(i.received_qty + i.written_off_qty >= i.dispatched_qty for i in t.items)
    t.status = "received" if done else "partially_received"
    if done:
        t.received_at = datetime.utcnow()
    notify(db, bid, "transfer_received", f"Transfer {t.transfer_no} {t.status.replace('_', ' ')}", None, "/transfers", t.to_branch_id)
    audit(ctx, "transfer.receive", "stock_transfer", t.id)
    db.commit()
    return t


def serialize(t: m.StockTransfer) -> dict:
    return {"id": t.id, "transfer_no": t.transfer_no, "from_branch_id": t.from_branch_id, "to_branch_id": t.to_branch_id,
            "status": t.status, "notes": t.notes, "created_at": t.created_at, "dispatched_at": t.dispatched_at,
            "received_at": t.received_at, "requested_by": t.requested_by, "approved_by": t.approved_by,
            "items": [{"id": i.id, "product_id": i.product_id, "quantity": i.quantity, "dispatched_qty": i.dispatched_qty,
                       "received_qty": i.received_qty, "written_off_qty": i.written_off_qty,
                       "in_transit": i.dispatched_qty - i.received_qty - i.written_off_qty} for i in t.items]}


def write_off(ctx, t, reason: str):
    """Close a partly-received transfer: the still-in-transit remainder is recorded as lost. Stock already left the source
    at dispatch and never reached the destination, so no stock movement is needed - the shortage is kept on the items
    and in the audit log so the ledger stays consistent."""
    ctx.check_branch(t.to_branch_id)
    _expect(t, "dispatched", "partially_received")
    lost = 0
    for i in t.items:
        rem = i.dispatched_qty - i.received_qty - i.written_off_qty
        i.written_off_qty += rem
        lost += rem
    if lost == 0:
        raise HTTPException(422, "Nothing in transit to write off")
    t.status, t.received_at = "received", datetime.utcnow()
    notify(ctx.db, ctx.business_id, "transfer_shortage", f"Transfer {t.transfer_no} closed short", f"{lost} units written off: {reason}", "/transfers", t.from_branch_id)
    audit(ctx, "transfer.write_off", "stock_transfer", t.id, {"units": lost, "reason": reason})
    ctx.db.commit()
    return t
