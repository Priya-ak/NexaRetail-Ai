"""POS checkout and returns. All money maths is server-side Decimal; the client only sends product ids/quantities."""
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .. import models as m
from .audit import audit, notify
from .common import D, get_owned, next_no, q2
from .inventory import apply_movement

METHODS = {"cash", "card", "upi", "bank_transfer"}


def price_line(unit_price: Decimal, qty: int, tax_rate: Decimal, disc_pct: Decimal, inclusive: bool) -> dict:
    gross = q2(unit_price * qty)
    disc = q2(gross * disc_pct / 100)
    after = gross - disc
    if inclusive:
        taxable = q2(after / (1 + tax_rate / 100))
        tax = after - taxable
        total = after
    else:
        taxable = after
        tax = q2(after * tax_rate / 100)
        total = after + tax
    return {"discount": disc, "taxable": taxable, "tax": tax, "total": total}


def _existing(db, business_id, key):
    return db.scalars(select(m.Sale).where(m.Sale.business_id == business_id, m.Sale.idempotency_key == key)).first()


def checkout(ctx, p) -> tuple[m.Sale, bool]:
    """Returns (sale, duplicate). Atomic: any failure rolls the whole transaction back."""
    db, s = ctx.db, ctx.settings
    bid = ctx.business_id
    if p.idempotency_key:
        ex = _existing(db, bid, p.idempotency_key)
        if ex:
            ctx.check_branch(ex.branch_id)
            return ex, True
    branch_id = ctx.resolve_branch(p.branch_id)
    if branch_id is None:
        raise HTTPException(422, "branch_id is required")
    branch = get_owned(db, m.Branch, branch_id, bid, "Branch")
    if branch.status != "active":
        raise HTTPException(409, "Branch is inactive")
    if not p.items:
        raise HTTPException(422, "Cart is empty")
    customer = get_owned(db, m.Customer, p.customer_id, bid, "Customer") if p.customer_id else None

    lines, subtotal, disc_total, tax_total = [], D(0), D(0), D(0)
    for it in p.items:
        prod = get_owned(db, m.Product, it.product_id, bid, "Product")
        if prod.status != "active":
            raise HTTPException(409, f"{prod.name} is archived and cannot be sold")
        dp = D(str(it.discount_pct or 0))
        if dp > 0 and not ctx.can("sales:discount_any") and dp > s.max_cashier_discount_pct:
            raise HTTPException(403, f"Discount above the allowed {s.max_cashier_discount_pct}% needs a manager")
        calc = price_line(prod.selling_price, it.quantity, prod.tax_rate if s.gst_enabled else D(0), dp, s.prices_include_tax)
        subtotal += calc["taxable"]; disc_total += calc["discount"]; tax_total += calc["tax"]
        lines.append((prod, it, dp, calc))
    grand = subtotal + tax_total

    # payments: sum must cover the total (or the customer buys on credit); cash may include change
    paid = sum((q2(x.amount) for x in p.payments), D(0))
    for x in p.payments:
        if x.method not in METHODS:
            raise HTTPException(422, f"Unsupported payment method {x.method}")
    change = D(0)
    pay_rows = [[x.method, q2(x.amount), x.reference] for x in p.payments]
    if paid > grand:
        change = paid - grand
        cash_total = sum((r[1] for r in pay_rows if r[0] == "cash"), D(0))
        if change > cash_total:
            raise HTTPException(422, "Overpayment can only be returned as cash change")
        rem = change
        for r in pay_rows:  # change is handed back out of the cash tendered
            if r[0] == "cash" and rem > 0:
                take = min(r[1], rem)
                r[1] -= take
                rem -= take
        paid = grand
    if paid < grand:
        if not (customer and s.credit_sales_enabled):
            raise HTTPException(422, f"Payment {paid} is less than total {grand}; select a customer for a credit sale")
    status = "paid" if paid >= grand else ("partial" if paid > 0 else "unpaid")

    sale = m.Sale(business_id=bid, branch_id=branch_id, cashier_id=ctx.user.id, customer_id=customer.id if customer else None,
                  invoice_no=next_no(db, m.Sale, m.Sale.invoice_no, bid, f"{s.invoice_prefix}-{branch.code}"),
                  subtotal=subtotal, discount_total=disc_total, tax_total=tax_total, grand_total=grand,
                  amount_paid=paid, change_due=change, payment_status=status, idempotency_key=p.idempotency_key,
                  notes=p.notes,
                  tax_snapshot={"gst_enabled": s.gst_enabled, "prices_include_tax": s.prices_include_tax,
                                "max_cashier_discount_pct": str(s.max_cashier_discount_pct)})
    db.add(sale)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        ex = _existing(db, bid, p.idempotency_key) if p.idempotency_key else None
        if ex:
            return ex, True
        raise HTTPException(409, "Could not allocate invoice number, retry")
    for prod, it, dp, calc in lines:
        sale.items.append(m.SaleItem(product_id=prod.id, name=prod.name, sku=prod.sku, hsn_code=prod.hsn_code,
                                     quantity=it.quantity, unit_price=prod.selling_price, unit_cost=prod.cost_price,
                                     discount_pct=dp, discount_amount=calc["discount"],
                                     tax_rate=prod.tax_rate if s.gst_enabled else D(0), taxable_value=calc["taxable"],
                                     tax_amount=calc["tax"], line_total=calc["total"]))
    db.flush()
    for prod, it, _, _ in lines:  # stock-out through the ledger (raises 409 if insufficient)
        apply_movement(db, business_id=bid, branch_id=branch_id, product_id=prod.id, qty_change=-it.quantity,
                       movement_type="sale", user_id=ctx.user.id, reference_type="sale", reference_id=sale.id,
                       reason=sale.invoice_no, unit_cost=prod.cost_price, allow_negative=s.allow_negative_stock)
    for method, amt, ref in pay_rows:
        if amt > 0:
            db.add(m.Payment(business_id=bid, branch_id=branch_id, sale_id=sale.id, direction="in", method=method,
                             amount=amt, reference=ref, created_by=ctx.user.id))
    if customer:
        customer.loyalty_points += int(grand // 100)
    audit(ctx, "sale.create", "sale", sale.id, {"invoice": sale.invoice_no, "total": str(grand)})
    db.commit()
    return sale, False


def process_return(ctx, sale_id: int, p) -> m.SalesReturn:
    db = ctx.db
    bid = ctx.business_id
    sale = get_owned(db, m.Sale, sale_id, bid, "Sale")
    ctx.check_branch(sale.branch_id)
    if p.refund_method not in METHODS:
        raise HTTPException(422, "Unsupported refund method")
    if not p.items:
        raise HTTPException(422, "Select at least one item")
    by_id = {i.id: i for i in sale.items}
    ret = m.SalesReturn(business_id=bid, branch_id=sale.branch_id, sale_id=sale.id, reason=p.reason,
                        return_no=next_no(db, m.SalesReturn, m.SalesReturn.return_no, bid, "RET"),
                        refund_amount=D(0), refund_method=p.refund_method, processed_by=ctx.user.id)
    db.add(ret)
    db.flush()
    total = D(0)
    seen = set()
    for it in p.items:
        si = by_id.get(it.sale_item_id)
        if not si or it.sale_item_id in seen:
            raise HTTPException(422, "Invalid or duplicate sale item")
        seen.add(it.sale_item_id)
        remaining = si.quantity - si.returned_qty
        if it.quantity > remaining:
            raise HTTPException(422, f"Cannot return {it.quantity} of {si.name}: only {remaining} eligible")
        if it.quantity == remaining:  # last units absorb rounding so refunds never exceed what was charged
            gross = si.line_total - si.refunded_amount
            net = si.taxable_value - sum((r.net_refund for r in db.scalars(select(m.SalesReturnItem).where(m.SalesReturnItem.sale_item_id == si.id))), D(0))
        else:
            gross = q2(si.line_total * it.quantity / si.quantity)
            net = q2(si.taxable_value * it.quantity / si.quantity)
        si.returned_qty += it.quantity
        si.refunded_amount += gross
        total += gross
        cost = si.unit_cost * it.quantity if it.restock else D(0)
        ret.items.append(m.SalesReturnItem(sale_item_id=si.id, product_id=si.product_id, quantity=it.quantity,
                                           restock=it.restock, refund_amount=gross, net_refund=net, restocked_cost=cost))
        if it.restock:  # damaged/non-resellable goods (restock=False) never touch available stock
            apply_movement(db, business_id=bid, branch_id=sale.branch_id, product_id=si.product_id, qty_change=it.quantity,
                           movement_type="customer_return", user_id=ctx.user.id, reference_type="sales_return",
                           reference_id=ret.id, reason=p.reason, unit_cost=si.unit_cost)
    ret.refund_amount = total
    db.flush()
    if total > 0:
        db.add(m.Payment(business_id=bid, branch_id=sale.branch_id, sale_id=sale.id, return_id=ret.id, direction="out",
                         method=p.refund_method, amount=total, created_by=ctx.user.id))
    sale.status = "returned" if all(i.returned_qty == i.quantity for i in sale.items) else "partially_returned"
    notify(db, bid, "sales_return", f"Return {ret.return_no}", f"Refund {total} for {sale.invoice_no}", "/sales", sale.branch_id)
    audit(ctx, "sale.return", "sales_return", ret.id, {"sale": sale.invoice_no, "refund": str(total)})
    db.commit()
    return ret


def receipt(db, sale: m.Sale) -> dict:
    biz = db.get(m.Business, sale.business_id)
    br = db.get(m.Branch, sale.branch_id)
    cashier = db.get(m.User, sale.cashier_id)
    cust = db.get(m.Customer, sale.customer_id) if sale.customer_id else None
    pays = db.scalars(select(m.Payment).where(m.Payment.sale_id == sale.id).order_by(m.Payment.id)).all()
    rets = db.scalars(select(m.SalesReturn).where(m.SalesReturn.sale_id == sale.id)).all()
    half = lambda v: q2(v / 2)  # intra-state supply shown as CGST + SGST
    return {
        "invoice_no": sale.invoice_no, "sold_at": sale.sold_at, "status": sale.status,
        "business": {"name": biz.name, "gstin": biz.gstin, "address": biz.address, "phone": biz.phone, "logo_url": biz.logo_url, "currency": biz.currency},
        "branch": {"name": br.name, "address": br.address, "phone": br.phone},
        "cashier": cashier.name, "customer": {"name": cust.name, "phone": cust.phone, "gstin": cust.gstin} if cust else {"name": "Walk-in Customer"},
        "items": [{"name": i.name, "sku": i.sku, "hsn_code": i.hsn_code, "quantity": i.quantity, "unit_price": i.unit_price,
                   "discount_amount": i.discount_amount, "tax_rate": i.tax_rate, "taxable_value": i.taxable_value,
                   "cgst": half(i.tax_amount), "sgst": i.tax_amount - half(i.tax_amount), "line_total": i.line_total,
                   "returned_qty": i.returned_qty} for i in sale.items],
        "subtotal": sale.subtotal, "discount_total": sale.discount_total, "tax_total": sale.tax_total,
        "grand_total": sale.grand_total, "amount_paid": sale.amount_paid, "change_due": sale.change_due,
        "balance_due": sale.grand_total - sale.amount_paid, "payment_status": sale.payment_status,
        "payments": [{"method": p.method, "amount": p.amount, "reference": p.reference, "direction": p.direction} for p in pays],
        "returns": [{"return_no": r.return_no, "refund_amount": r.refund_amount, "created_at": r.created_at} for r in rets],
        "tax_snapshot": sale.tax_snapshot,
    }
