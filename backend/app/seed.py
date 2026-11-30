"""Deterministic synthetic demo data for UrbanStyle Retail (fictional). Run: python -m app.seed [--reset]"""
import random, sys
from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS
from sqlalchemy import select
from . import models as m
from .core.db import Base, SessionLocal, engine
from .core.deps import Ctx
from .core.security import hash_password
from .schemas import (CartLine, PayLine, POIn, POLine, ReceiveIn, ReceiveLine, ReturnIn, ReturnLine, SaleIn, TransferIn,
                      TransferLine, TransferRecvIn, TransferRecvLine)
from .services import pos, purchasing, transfers
from .services.audit import notify
from .services.common import D, q2
from .services.inventory import apply_movement

DEMO_PASSWORD = "Demo@12345"  # development/demo only
CATALOG = {
    "Shirts": [("Classic Oxford Shirt", 899, 499), ("Slim Fit Check Shirt", 1099, 620), ("Linen Casual Shirt", 1299, 740), ("Formal White Shirt", 999, 540), ("Denim Shirt", 1399, 800)],
    "T-Shirts": [("Basic Crew T-Shirt", 399, 190), ("Graphic Print Tee", 549, 270), ("Polo T-Shirt", 699, 340), ("Oversized Tee", 649, 320), ("V-Neck Tee", 449, 220)],
    "Jeans": [("Slim Fit Jeans", 1499, 820), ("Straight Fit Jeans", 1399, 770), ("Skinny Jeans", 1599, 880), ("Relaxed Fit Jeans", 1449, 800), ("Stretch Denim Jeans", 1699, 930)],
    "Trousers": [("Chino Trousers", 1199, 650), ("Formal Trousers", 1299, 700), ("Cargo Trousers", 1349, 740), ("Jogger Pants", 899, 470), ("Pleated Trousers", 1249, 680)],
    "Kurtis": [("Cotton Straight Kurti", 799, 400), ("Printed A-Line Kurti", 899, 450), ("Embroidered Kurti", 1199, 620), ("Anarkali Kurti", 1499, 780), ("Rayon Long Kurti", 849, 430)],
    "Sarees": [("Cotton Saree", 1299, 700), ("Silk Blend Saree", 2999, 1700), ("Kanchipuram Style Saree", 5499, 3300), ("Georgette Party Saree", 2199, 1250), ("Handloom Saree", 1799, 980)],
    "Dresses": [("Floral Summer Dress", 1599, 850), ("Maxi Dress", 1899, 1000), ("Wrap Dress", 1699, 900), ("Casual Midi Dress", 1499, 780), ("Party Dress", 2299, 1250)],
    "Accessories": [("Leather Belt", 599, 260), ("Canvas Wallet", 499, 220), ("Cotton Scarf", 349, 150), ("Cap", 299, 120), ("Sunglasses", 799, 360)],
}
BRANCHES = [("Chennai Central", "CHC", "12 Mount Road, Chennai 600002", 1.0), ("Anna Nagar", "ANN", "4th Avenue, Anna Nagar, Chennai 600040", 0.8),
            ("Tambaram", "TMB", "GST Road, Tambaram, Chennai 600045", 0.5)]
SUPPLIERS = [("Madurai Textiles", "Ravi Kumar", 6), ("Erode Cotton Mills", "S. Priya", 8), ("Surat Fashion House", "Amit Shah", 10), ("Chennai Accessories Co", "N. Fathima", 4)]
CUSTOMERS = ["Aarav Menon", "Divya Lakshmi", "Karthik Raja", "Meena Sundaram", "Nikhil Varma", "Priya Natarajan", "Rahul Iyer", "Sneha Reddy",
             "Vignesh Kumar", "Lakshmi Narayanan", "Farhan Ali", "Anitha Balan"]


def _user(db, email, name, super_admin=False):
    u = m.User(email=email, name=name, password_hash=hash_password(DEMO_PASSWORD), is_super_admin=super_admin, email_verified=True)
    db.add(u)
    db.flush()
    return u


def seed_demo(db, reset: bool = False) -> dict:
    if db.query(m.Business).filter_by(name="UrbanStyle Retail").first():
        return {"status": "exists"}
    rnd = random.Random(42)
    today = date.today()
    _user(db, "admin@nexaretail.demo", "Platform Admin", True)
    biz = m.Business(name="UrbanStyle Retail", business_type="Clothing Retail", gstin="33AAAAA0000A1Z5", email="hello@urbanstyle.demo",
                     phone="+91 44 0000 0000", address="Chennai, Tamil Nadu (DEMO DATA)", is_demo=True, created_at=datetime.utcnow() - timedelta(days=90))
    db.add(biz)
    db.flush()
    db.add(m.BusinessSettings(business_id=biz.id))
    for n in ("Rent", "Electricity", "Transport", "Packaging", "Maintenance", "Salaries", "Other"):
        db.add(m.ExpenseCategory(business_id=biz.id, name=n))
    branches = []
    for name, code, addr, _ in BRANCHES:
        b = m.Branch(business_id=biz.id, name=name, code=code, address=addr, phone="+91 44 1111 000%d" % len(branches), operating_hours="10:00-21:30")
        db.add(b)
        branches.append(b)
    db.flush()

    def member(email, name, role, branch=None, code=None):
        u = _user(db, email, name)
        ms = m.Membership(business_id=biz.id, user_id=u.id, role=role, branch_id=branch.id if branch else None, employee_code=code,
                          joined_on=today - timedelta(days=200))
        db.add(ms)
        db.flush()
        return u, ms
    owner, owner_ms = member("owner@urbanstyle.demo", "Arjun Subramanian", "owner", code="E001")
    managers = [member("manager@urbanstyle.demo", "Deepa Raman", "branch_manager", branches[0], "E002"),
                member("manager.anna@urbanstyle.demo", "Suresh Babu", "branch_manager", branches[1], "E003"),
                member("manager.tambaram@urbanstyle.demo", "Kavitha Selvam", "branch_manager", branches[2], "E004")]
    cashiers = [member("cashier@urbanstyle.demo", "Ramesh Kumar", "cashier", branches[0], "E005"),
                member("cashier.anna@urbanstyle.demo", "Janani Devi", "cashier", branches[1], "E006"),
                member("cashier.tambaram@urbanstyle.demo", "Mohan Raj", "cashier", branches[2], "E007")]
    inv_u, _ = member("inventory@urbanstyle.demo", "Lakshmi Priya", "inventory_manager", code="E008")
    acc_u, _ = member("accountant@urbanstyle.demo", "Vijay Anand", "accountant", code="E009")
    for br, (mu, _) in zip(branches, managers):
        br.manager_user_id = mu.id

    sups = []
    for i, (n, c, lt) in enumerate(SUPPLIERS, 1):
        s = m.Supplier(business_id=biz.id, name=n, code=f"SUP-{i:04d}", contact_person=c, phone=f"+91 98400 0{i}000", email=f"sales@supplier{i}.demo",
                       payment_terms="Net 30", lead_time_days=lt, gstin=f"33BBBBB000{i}B1Z9")
        db.add(s)
        sups.append(s)
    custs = []
    for i, n in enumerate(CUSTOMERS, 1):
        c = m.Customer(business_id=biz.id, name=n, code=f"CUST-{i:04d}", phone=f"+91 99400 1{i:04d}", email=f"{n.split()[0].lower()}@mail.demo")
        db.add(c)
        custs.append(c)
    db.flush()

    products, ean = [], 8901000000000
    for ci, (cat_name, items) in enumerate(CATALOG.items()):
        cat = m.Category(business_id=biz.id, name=cat_name, description=f"{cat_name} collection")
        db.add(cat)
        db.flush()
        for pi, (pname, price, cost) in enumerate(items):
            ean += 17
            sup = sups[3] if cat_name == "Accessories" else sups[(ci + pi) % 3]
            tax = D(12) if price > 1000 else D(5)  # illustrative GST slabs
            p = m.Product(business_id=biz.id, name=pname, sku=f"{cat_name[:3].upper()}-{pi + 1:03d}", barcode=str(ean), category_id=cat.id, supplier_id=sup.id,
                          brand="UrbanStyle", hsn_code="6109" if "Tee" in pname else "6205", cost_price=D(cost), selling_price=D(price), tax_rate=tax,
                          min_stock=8, reorder_qty=40, description=f"{pname} (demo product)")
            db.add(p)
            products.append(p)
    db.flush()

    # opening stock, 75 days ago
    start = datetime.combine(today - timedelta(days=75), datetime.min.time()) + timedelta(hours=9)
    for b_i, br in enumerate(branches):
        for p in products:
            qty = rnd.randint(70, 130) if b_i == 0 else rnd.randint(45, 90)
            if p.name in ("Kanchipuram Style Saree", "Party Dress"):
                qty = rnd.randint(12, 20)
            apply_movement(db, business_id=biz.id, branch_id=br.id, product_id=p.id, qty_change=qty, movement_type="opening_stock", user_id=owner.id,
                           reason="Opening stock (demo)", unit_cost=p.cost_price, at=start)
    db.flush()

    # historical sales (direct inserts, back-dated, stock via the ledger)
    dead = {"Kanchipuram Style Saree", "Wrap Dress"}  # intentionally slow/no-sale products
    pay_pool = ["cash", "cash", "card", "upi", "upi", "bank_transfer"]
    seq = {b.id: 0 for b in branches}
    stock_cache = {}
    for d in range(75, -1, -1):
        day = today - timedelta(days=d)
        growth = 0.75 + 0.5 * (75 - d) / 75
        for b_i, br in enumerate(branches):
            n_sales = int(rnd.randint(6, 12) * BRANCHES[b_i][3] * growth * (1.45 if day.weekday() >= 5 else 1.0))
            if b_i == 2 and d < 20:
                n_sales = int(n_sales * 0.7)  # Tambaram dips recently (insight demo)
            for _ in range(n_sales):
                cashier = cashiers[b_i][0]
                t = datetime.combine(day, datetime.min.time()) + timedelta(hours=10, minutes=rnd.randint(0, 690))
                if t > datetime.utcnow():
                    continue
                lines = []
                for _l in range(rnd.choice([1, 1, 2, 2, 3])):
                    p = rnd.choice([x for x in products if x.name not in dead] if rnd.random() > 0.01 else products)
                    cat_boost = p.sku.startswith("T-S") and d < 14 and rnd.random() < 0.4
                    qty = rnd.choice([1, 1, 1, 2]) + (1 if cat_boost else 0)
                    key = (br.id, p.id)
                    have = stock_cache.get(key)
                    if have is None:
                        have = stock_cache[key] = db.scalar(select(m.InventoryBalance.quantity_on_hand).where(m.InventoryBalance.branch_id == br.id, m.InventoryBalance.product_id == p.id))
                    if have < qty + (3 if d > 3 else 0):
                        continue
                    stock_cache[key] -= qty
                    lines.append((p, qty))
                if not lines:
                    continue
                seq[br.id] += 1
                tot_sub = tot_tax = tot_disc = D(0)
                items = []
                for p, qty in lines:
                    dp = D(10) if rnd.random() < 0.08 else D(0)
                    c = pos.price_line(p.selling_price, qty, p.tax_rate, dp, False)
                    tot_sub += c["taxable"]; tot_tax += c["tax"]; tot_disc += c["discount"]
                    items.append(m.SaleItem(product_id=p.id, name=p.name, sku=p.sku, hsn_code=p.hsn_code, quantity=qty, unit_price=p.selling_price,
                                            unit_cost=p.cost_price, discount_pct=dp, discount_amount=c["discount"], tax_rate=p.tax_rate,
                                            taxable_value=c["taxable"], tax_amount=c["tax"], line_total=c["total"]))
                grand = tot_sub + tot_tax
                cust = rnd.choice(custs) if rnd.random() < 0.35 else None
                credit = cust is not None and rnd.random() < 0.04
                paid = grand if not credit else q2(grand * D("0.5"))
                sale = m.Sale(business_id=biz.id, branch_id=br.id, invoice_no=f"INV-{br.code}-{seq[br.id]:05d}", cashier_id=cashier.id,
                              customer_id=cust.id if cust else None, sold_at=t, subtotal=tot_sub, discount_total=tot_disc, tax_total=tot_tax,
                              grand_total=grand, amount_paid=paid, payment_status="paid" if not credit else "partial",
                              tax_snapshot={"gst_enabled": True, "prices_include_tax": False}, items=items)
                db.add(sale)
                db.flush()
                for p, qty in lines:
                    apply_movement(db, business_id=biz.id, branch_id=br.id, product_id=p.id, qty_change=-qty, movement_type="sale", user_id=cashier.id,
                                   reference_type="sale", reference_id=sale.id, reason=sale.invoice_no, unit_cost=p.cost_price, at=t)
                method = rnd.choice(pay_pool)
                db.add(m.Payment(business_id=biz.id, branch_id=br.id, sale_id=sale.id, direction="in", method=method, amount=paid, created_by=cashier.id, created_at=t))
    db.flush()
    db.query(m.Notification).delete()  # drop notifications generated by back-dated history; re-create meaningful ones below

    # expenses (3 months)
    cats = {c.name: c for c in db.scalars(select(m.ExpenseCategory).where(m.ExpenseCategory.business_id == biz.id))}
    for mo in range(3):
        base = (today.replace(day=1) - timedelta(days=30 * mo)).replace(day=1)
        for br in branches:
            for cn, amt in (("Rent", 65000 if br.code == "CHC" else 42000), ("Electricity", rnd.randint(7000, 14000)), ("Salaries", 120000 if br.code == "CHC" else 85000)):
                if base + timedelta(days=4) <= today:
                    db.add(m.Expense(business_id=biz.id, category_id=cats[cn].id, branch_id=br.id, description=f"{cn} - {base:%b %Y}", amount=D(amt),
                                     expense_date=base + timedelta(days=4), payment_method="bank_transfer", created_by=acc_u.id))
        db.add(m.Expense(business_id=biz.id, category_id=cats["Packaging"].id, branch_id=branches[0].id, description="Carry bags and tissue paper", amount=D(rnd.randint(3000, 6000)),
                         expense_date=base + timedelta(days=9), payment_method="cash", created_by=acc_u.id))
    db.commit()

    # service-driven workflows (real code paths): POs, transfers, a live sale and returns
    def ctx_for(user, role, branch=None):
        ms = db.scalars(select(m.Membership).where(m.Membership.user_id == user.id)).first()
        return Ctx(db, user, ms)
    c_inv, c_owner, c_mgr = ctx_for(inv_u, "inventory_manager"), ctx_for(owner, "owner"), ctx_for(managers[0][0], "branch_manager")
    by_sku = {p.sku: p for p in products}

    def po(supplier, branch, skus, qty, steps):
        o = purchasing.create_po(c_inv, POIn(supplier_id=supplier.id, branch_id=branch.id, order_date=today - timedelta(days=rnd.randint(3, 20)),
                                             expected_date=today + timedelta(days=5), items=[POLine(product_id=by_sku[s].id, quantity=qty) for s in skus]))
        for st in steps:
            purchasing.transition(c_owner if st == "approve" else c_inv, o, st)
        return o
    po1 = po(sups[0], branches[0], ["SHI-001", "SHI-002", "SHI-003"], 40, ["submit", "approve"])
    purchasing.receive(c_inv, po1, ReceiveIn(items=[ReceiveLine(po_item_id=i.id, received_qty=i.quantity) for i in po1.items], notes="Full delivery"))
    po2 = po(sups[1], branches[1], ["T-S-001", "T-S-002"], 60, ["submit", "approve"])
    purchasing.receive(c_inv, po2, ReceiveIn(items=[ReceiveLine(po_item_id=po2.items[0].id, received_qty=35, damaged_qty=2)], notes="Partial; 2 damaged"))
    po(sups[2], branches[0], ["KUR-001", "KUR-002"], 50, ["submit", "approve"])
    po(sups[3], branches[2], ["ACC-001", "ACC-004"], 80, ["submit"])
    po(sups[0], branches[1], ["JEA-001"], 30, [])
    pay_o = c_owner
    db.add(m.SupplierPayment(business_id=biz.id, supplier_id=sups[0].id, po_id=po1.id, amount=po1.total / 2, method="bank_transfer", reference="NEFT-DEMO-1", created_by=acc_u.id))

    t1 = transfers.create(c_inv, TransferIn(from_branch_id=branches[0].id, to_branch_id=branches[1].id, notes="Rebalance jeans", items=[TransferLine(product_id=by_sku["JEA-001"].id, quantity=15)]))
    transfers.approve(c_owner, t1); transfers.dispatch(c_owner, t1)
    transfers.receive(c_owner, t1, TransferRecvIn(items=[TransferRecvLine(item_id=t1.items[0].id, received_qty=15)]))
    t2 = transfers.create(c_inv, TransferIn(from_branch_id=branches[0].id, to_branch_id=branches[2].id, items=[TransferLine(product_id=by_sku["KUR-004"].id, quantity=20)]))
    transfers.approve(c_owner, t2); transfers.dispatch(c_owner, t2)
    transfers.create(c_inv, TransferIn(from_branch_id=branches[1].id, to_branch_id=branches[2].id, items=[TransferLine(product_id=by_sku["SHI-004"].id, quantity=10)]))

    c_cash = ctx_for(cashiers[0][0], "cashier")
    sale, _ = pos.checkout(c_cash, SaleIn(branch_id=branches[0].id, customer_id=custs[0].id, idempotency_key="demo-live-sale",
                                          items=[CartLine(product_id=by_sku["JEA-001"].id, quantity=2), CartLine(product_id=by_sku["ACC-001"].id, quantity=1)],
                                          payments=[PayLine(method="cash", amount=D(5000))]))
    pos.process_return(c_mgr, sale.id, ReturnIn(items=[ReturnLine(sale_item_id=sale.items[1].id, quantity=1, restock=False)], reason="Defective stitching", refund_method="cash"))
    pos.process_return(c_mgr, sale.id, ReturnIn(items=[ReturnLine(sale_item_id=sale.items[0].id, quantity=1, restock=True)], reason="Wrong size", refund_method="upi"))
    notify(db, biz.id, "info", "Welcome to NexaRetail ERP (demo)", "This workspace contains synthetic demo data.", "/dashboard")
    db.commit()
    return {"status": "seeded", "business_id": biz.id, "products": len(products), "sales": sum(seq.values())}


def main():
    reset = "--reset" in sys.argv
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        print(seed_demo(db))
    print(f"Demo password for every demo account: {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
