"""Latency / memory benchmark on a throwaway SQLite DB. Usage: python scripts/benchmark.py [extra_sales]
Measures in-process (TestClient), so network time is excluded. Results depend on the machine it runs on."""
import os, platform, random, statistics, sys, tempfile, time
from datetime import datetime, timedelta

extra = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
tmp = tempfile.mkdtemp(prefix="nexa_bench_")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(tmp, 'bench.db')}"
os.environ["LOCAL_STORAGE_PATH"] = os.path.join(tmp, "up")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from app import models as m
from app.core.db import Base, SessionLocal, engine
from app.main import app
from app.seed import seed_demo

Base.metadata.create_all(engine)
with SessionLocal() as db:
    t0 = time.perf_counter()
    seed_demo(db)
    print(f"seed (demo data): {time.perf_counter() - t0:.1f}s")
    if extra:  # bulk-add history so aggregates run on a realistic volume
        rnd = random.Random(1)
        prods = db.scalars(select(m.Product)).all()
        br = db.scalars(select(m.Branch)).all()
        cashier = db.scalars(select(m.User).where(m.User.email == "cashier@urbanstyle.demo")).first()
        now = datetime.utcnow()
        last = db.scalar(select(m.Sale.id).order_by(m.Sale.id.desc()))
        sales, items = [], []
        for k in range(extra):
            sid = last + 1 + k
            p, b = rnd.choice(prods), rnd.choice(br)
            q = rnd.randint(1, 3)
            tax = round(float(p.selling_price) * q * float(p.tax_rate) / 100, 2)
            sub = float(p.selling_price) * q
            sales.append(dict(id=sid, business_id=p.business_id, branch_id=b.id, invoice_no=f"BEN-{b.code}-{sid:07d}", cashier_id=cashier.id,
                              sold_at=now - timedelta(days=rnd.randint(0, 29), minutes=rnd.randint(0, 600)), subtotal=sub, discount_total=0, tax_total=tax,
                              grand_total=sub + tax, amount_paid=sub + tax, change_due=0, payment_status="paid", status="completed"))
            items.append(dict(sale_id=sid, product_id=p.id, name=p.name, sku=p.sku, quantity=q, unit_price=p.selling_price, unit_cost=p.cost_price,
                              discount_pct=0, discount_amount=0, tax_rate=p.tax_rate, taxable_value=sub, tax_amount=tax, line_total=sub + tax,
                              returned_qty=0, refunded_amount=0))
        t0 = time.perf_counter()
        db.execute(insert(m.Sale), sales)
        db.execute(insert(m.SaleItem), items)
        db.commit()
        print(f"bulk-inserted {extra} extra sales in {time.perf_counter() - t0:.1f}s")
    n_sales = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(m.Sale))
    n_mov = db.scalar(select(__import__("sqlalchemy").func.count()).select_from(m.StockMovement))

c = TestClient(app)
tok = c.post("/auth/login", json={"email": "owner@urbanstyle.demo", "password": "Demo@12345"}).json()["access_token"]
H = {"Authorization": f"Bearer {tok}"}
ctok = c.post("/auth/login", json={"email": "cashier@urbanstyle.demo", "password": "Demo@12345"}).json()["access_token"]
CH = {"Authorization": f"Bearer {ctok}"}
prod = c.get("/products", params={"page_size": 5}, headers=H).json()["items"][0]
rows = []


def bench(name, fn, n=30):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        r = fn()
        ts.append((time.perf_counter() - t) * 1000)
        assert r.status_code in (200, 201), (name, r.status_code, r.text[:200])
    ts.sort()
    rows.append((name, n, statistics.median(ts), ts[int(len(ts) * 0.95) - 1], ts[-1]))


get = lambda url, **kw: (lambda: c.get(url, headers=H, **kw))
from app.api import auth as _auth
_auth._attempts.clear()  # the login rate limiter (10 / 5 min) would otherwise reject the benchmark
bench("login (PBKDF2 200k)", lambda: c.post("/auth/login", json={"email": "owner@urbanstyle.demo", "password": "Demo@12345"}), 8)
bench("products page (25 rows)", get("/products", params={"page_size": 25}))
bench("product search 'jeans'", get("/products", params={"q": "jeans"}))
bench("barcode lookup", get(f"/products/barcode/{prod['barcode']}", params={"branch_id": 1}))
bench("stock lookup (one product)", get(f"/inventory/{prod['id']}"))
bench("inventory list (25 rows)", get("/inventory", params={"page_size": 25}))
bench("sales list (25 rows)", get("/sales", params={"page_size": 25}))
bench("dashboard overview, last 30d", get("/analytics/overview", params={"rng": "last30"}), 10)
bench("reorder suggestions", get("/ai/reorder-suggestions"), 10)
bench("AI insights", get("/ai/insights"), 10)
bench("sales report -> xlsx export", get("/reports/export", params={"name": "sales"}), 5)
pid = prod["id"]
assert c.post("/inventory/opening-stock", headers=H, json={"branch_id": 1, "product_id": pid, "quantity": 500}).status_code == 201
n = [0]


def sale():
    n[0] += 1
    return c.post("/sales", headers=CH, json={"branch_id": 1, "items": [{"product_id": pid, "quantity": 1}], "payments": [{"method": "cash", "amount": 5000}]})


bench("checkout (1 line, cash)", sale, 40)
rss = psutil.Process().memory_info().rss / 1e6

out = [f"Machine: {platform.processor() or platform.machine()}, {psutil.cpu_count()} logical CPUs, {psutil.virtual_memory().total / 1e9:.1f} GB RAM, Python {platform.python_version()}",
       f"Dataset: {n_sales} sales, {n_mov} stock movements, SQLite (WAL). In-process requests (no network).",
       "", "| Operation | Runs | Median ms | p95 ms | Max ms |", "|---|---:|---:|---:|---:|"]
out += [f"| {a} | {b} | {x:.0f} | {y:.0f} | {z:.0f} |" for a, b, x, y, z in rows]
out += ["", f"Process RSS after the run (API + test client + benchmark): {rss:.0f} MB"]
print("\n".join(out))
open(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "docs", "performance.md"), "w", encoding="utf-8").write(
    "# Performance measurements\n\nGenerated by `backend/scripts/benchmark.py` (run `python scripts/benchmark.py 20000`). Numbers are specific to the machine below and are **not a guarantee** for a 4 GB laptop.\n\n" + "\n".join(out) + "\n")
