"""Inventory ledger. EVERY stock change goes through apply_movement(): ledger row + balance in one transaction."""
from fastapi import HTTPException
from sqlalchemy import func, select
from .. import models as m
from .audit import notify


def get_balance(db, business_id: int, branch_id: int, product_id: int, create: bool = True):
    q = select(m.InventoryBalance).where(
        m.InventoryBalance.branch_id == branch_id, m.InventoryBalance.product_id == product_id,
        m.InventoryBalance.business_id == business_id).with_for_update()
    bal = db.scalars(q).first()
    if not bal and create:
        bal = m.InventoryBalance(business_id=business_id, branch_id=branch_id, product_id=product_id, quantity_on_hand=0)
        db.add(bal)
        db.flush()
    return bal


def apply_movement(db, *, business_id: int, branch_id: int, product_id: int, qty_change: int, movement_type: str,
                   user_id: int | None, reference_type: str | None = None, reference_id: int | None = None,
                   reason: str | None = None, unit_cost=None, allow_negative: bool = False, at=None) -> m.StockMovement:
    if movement_type not in m.MOVEMENT_TYPES:
        raise ValueError(f"unknown movement type {movement_type}")
    if qty_change == 0:
        raise HTTPException(422, "Quantity change cannot be zero")
    bal = get_balance(db, business_id, branch_id, product_id)
    old = bal.quantity_on_hand
    new = old + qty_change
    if new < 0 and not allow_negative:
        p = db.get(m.Product, product_id)
        raise HTTPException(409, f"Insufficient stock for {p.name if p else product_id}: available {old}, requested {-qty_change}")
    bal.quantity_on_hand = new
    mv = m.StockMovement(business_id=business_id, branch_id=branch_id, product_id=product_id,
                         movement_type=movement_type, quantity_change=qty_change, balance_after=new,
                         unit_cost=unit_cost, reference_type=reference_type, reference_id=reference_id,
                         reason=reason, user_id=user_id)
    if at is not None:  # only used by the demo seeder to back-date history
        mv.created_at = at
    db.add(mv)
    db.flush()
    if qty_change < 0:  # alert when the level crosses the threshold downward
        p = db.get(m.Product, product_id)
        level = bal.reorder_level if bal.reorder_level is not None else p.min_stock
        if new == 0 and old > 0:
            notify(db, business_id, "out_of_stock", f"Out of stock: {p.name}", f"{p.sku} is out of stock", "/inventory", branch_id)
        elif new <= level < old:
            notify(db, business_id, "low_stock", f"Low stock: {p.name}", f"{p.sku} has {new} left (minimum {level})", "/inventory", branch_id)
    return mv


def reconcile(db, business_id: int) -> list[dict]:
    """Compare balances with the ledger sum. Returns mismatches (empty list = consistent)."""
    led = {(b, p): s for b, p, s in db.execute(
        select(m.StockMovement.branch_id, m.StockMovement.product_id, func.sum(m.StockMovement.quantity_change))
        .where(m.StockMovement.business_id == business_id)
        .group_by(m.StockMovement.branch_id, m.StockMovement.product_id))}
    bal = {(b.branch_id, b.product_id): b.quantity_on_hand for b in db.scalars(
        select(m.InventoryBalance).where(m.InventoryBalance.business_id == business_id))}
    out = []
    for key in set(led) | set(bal):
        if int(led.get(key, 0) or 0) != bal.get(key, 0):
            out.append({"branch_id": key[0], "product_id": key[1], "ledger": int(led.get(key, 0) or 0),
                        "balance": bal.get(key, 0)})
    return out
