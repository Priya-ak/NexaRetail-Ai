"""Business, settings, branches, employees, categories, products, customers, suppliers."""
import csv, io, os, uuid
from datetime import datetime, timedelta
from decimal import Decimal
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from ..core.config import settings as cfg
from ..core.deps import Ctx, get_ctx, require
from ..core.permissions import ROLES
from ..core.security import hash_password
from .. import models as m, schemas as s
from ..services.audit import audit, notify
from ..services.common import D, get_owned, page, q2, to_dict
from ..services.inventory import apply_movement

router = APIRouter()


def _commit(db, what="record"):
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        msg = str(e.orig).lower()
        if "unique" in msg or "duplicate" in msg:
            raise HTTPException(409, f"Duplicate {what}: a unique value (SKU, barcode, code or name) already exists")
        raise HTTPException(409, f"Could not save {what}: {e.orig}")


# ---------------- business ----------------
@router.get("/business", tags=["business"])
def get_business(ctx: Ctx = Depends(get_ctx)):
    return to_dict(ctx.db.get(m.Business, ctx.business_id))


@router.put("/business", tags=["business"])
def put_business(p: s.BusinessIn, ctx: Ctx = Depends(require("business:write"))):
    b = ctx.db.get(m.Business, ctx.business_id)
    for k, v in p.model_dump().items():
        setattr(b, k, v)
    audit(ctx, "business.update", "business", b.id)
    ctx.db.commit()
    return to_dict(b)


@router.get("/business/settings", tags=["business"])
def get_settings(ctx: Ctx = Depends(get_ctx)):
    return to_dict(ctx.settings)


@router.put("/business/settings", tags=["business"])
def put_settings(p: s.SettingsIn, ctx: Ctx = Depends(require("settings:write"))):
    st = ctx.settings
    for k, v in p.model_dump().items():
        setattr(st, k, v)
    audit(ctx, "settings.update", "business_settings", st.id)
    ctx.db.commit()
    return to_dict(st)


# ---------------- branches ----------------
def _branch_stats(db, b: m.Branch) -> dict:
    since = datetime.utcnow() - timedelta(days=30)
    cnt, rev = db.execute(select(func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0))
                          .where(m.Sale.branch_id == b.id, m.Sale.sold_at >= since)).one()
    units, val = db.execute(select(func.coalesce(func.sum(m.InventoryBalance.quantity_on_hand), 0),
                                   func.coalesce(func.sum(m.InventoryBalance.quantity_on_hand * m.Product.cost_price), 0))
                            .join(m.Product, m.Product.id == m.InventoryBalance.product_id)
                            .where(m.InventoryBalance.branch_id == b.id)).one()
    return {"sales_30d": cnt, "revenue_30d": rev, "stock_units": units, "stock_value": val}


@router.get("/branches", tags=["branches"])
def list_branches(ctx: Ctx = Depends(require("branches:read"))):
    q = select(m.Branch).where(m.Branch.business_id == ctx.business_id).order_by(m.Branch.name)
    q = ctx.scope(q, m.Branch.id)
    return [to_dict(b) for b in ctx.db.scalars(q)]


@router.post("/branches", status_code=201, tags=["branches"])
def create_branch(p: s.BranchIn, ctx: Ctx = Depends(require("branches:write"))):
    if p.manager_user_id:
        get_owned(ctx.db, m.Membership, ctx.db.scalar(select(m.Membership.id).where(
            m.Membership.user_id == p.manager_user_id, m.Membership.business_id == ctx.business_id)), ctx.business_id, "Manager")
    b = m.Branch(business_id=ctx.business_id, **p.model_dump())
    ctx.db.add(b)
    _commit(ctx.db, "branch")
    audit(ctx, "branch.create", "branch", b.id)
    ctx.db.commit()
    return to_dict(b)


@router.get("/branches/{id}", tags=["branches"])
def get_branch(id: int, ctx: Ctx = Depends(require("branches:read"))):
    b = get_owned(ctx.db, m.Branch, id, ctx.business_id, "Branch")
    ctx.check_branch(b.id)
    return {**to_dict(b), **_branch_stats(ctx.db, b)}


@router.put("/branches/{id}", tags=["branches"])
def put_branch(id: int, p: s.BranchIn, ctx: Ctx = Depends(require("branches:write"))):
    b = get_owned(ctx.db, m.Branch, id, ctx.business_id, "Branch")
    for k, v in p.model_dump().items():
        setattr(b, k, v)
    _commit(ctx.db, "branch")
    audit(ctx, "branch.update", "branch", b.id)
    ctx.db.commit()
    return to_dict(b)


@router.delete("/branches/{id}", tags=["branches"])
def del_branch(id: int, ctx: Ctx = Depends(require("branches:write"))):
    b = get_owned(ctx.db, m.Branch, id, ctx.business_id, "Branch")
    b.status = "inactive"  # soft delete: history must remain
    audit(ctx, "branch.deactivate", "branch", b.id)
    ctx.db.commit()
    return {"ok": True}


# ---------------- employees ----------------
def _emp(ms: m.Membership) -> dict:
    return {"id": ms.user_id, "membership_id": ms.id, "name": ms.user.name, "email": ms.user.email, "phone": ms.user.phone,
            "role": ms.role, "branch_id": ms.branch_id, "employee_code": ms.employee_code, "joined_on": ms.joined_on,
            "status": ms.status}


def _emp_row(ctx, uid: int) -> m.Membership:
    ms = ctx.db.scalars(select(m.Membership).where(m.Membership.user_id == uid, m.Membership.business_id == ctx.business_id)).first()
    if not ms:
        raise HTTPException(404, "Employee not found")
    if ctx.restricted and ms.branch_id != ctx.branch_id:
        raise HTTPException(403, "Employee belongs to another branch")
    return ms


def _check_role(role: str, branch_id, ctx):
    if role not in ROLES:
        raise HTTPException(422, "Unknown role")
    if role in ("branch_manager", "cashier") and not branch_id:
        raise HTTPException(422, f"A branch is required for {role}")
    if branch_id:
        get_owned(ctx.db, m.Branch, branch_id, ctx.business_id, "Branch")


@router.get("/employees", tags=["employees"])
def list_employees(ctx: Ctx = Depends(require("employees:read")), role: str | None = None):
    q = select(m.Membership).where(m.Membership.business_id == ctx.business_id).order_by(m.Membership.id)
    q = ctx.scope(q, m.Membership.branch_id)
    if role:
        q = q.where(m.Membership.role == role)
    return [_emp(x) for x in ctx.db.scalars(q).unique()]


@router.post("/employees", status_code=201, tags=["employees"])
def create_employee(p: s.EmployeeIn, ctx: Ctx = Depends(require("employees:write"))):
    _check_role(p.role, p.branch_id, ctx)
    if not p.password:
        raise HTTPException(422, "A temporary password is required")
    if ctx.db.query(m.User).filter_by(email=p.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    # Owner-created accounts are trusted by the owner, so they skip email verification.
    u = m.User(email=p.email.lower(), name=p.name, phone=p.phone, password_hash=hash_password(p.password), email_verified=True)
    ctx.db.add(u)
    ctx.db.flush()
    ms = m.Membership(business_id=ctx.business_id, user_id=u.id, role=p.role, branch_id=p.branch_id,
                      employee_code=p.employee_code, status=p.status)
    ctx.db.add(ms)
    notify(ctx.db, ctx.business_id, "employee_created", f"New employee: {p.name}", p.role, "/employees")
    audit(ctx, "employee.create", "user", u.id, {"role": p.role})
    _commit(ctx.db, "employee")
    return _emp(ms)


@router.get("/employees/{id}", tags=["employees"])
def get_employee(id: int, ctx: Ctx = Depends(require("employees:read"))):
    ms = _emp_row(ctx, id)
    since = datetime.utcnow() - timedelta(days=30)
    cnt, tot = ctx.db.execute(select(func.count(m.Sale.id), func.coalesce(func.sum(m.Sale.grand_total), 0)).where(
        m.Sale.cashier_id == id, m.Sale.business_id == ctx.business_id, m.Sale.sold_at >= since)).one()
    acts = ctx.db.scalars(select(m.AuditLog).where(m.AuditLog.user_id == id, m.AuditLog.business_id == ctx.business_id)
                          .order_by(m.AuditLog.id.desc()).limit(15)).all()
    return {**_emp(ms), "sales_30d": cnt, "revenue_30d": tot, "recent_activity": [to_dict(a) for a in acts]}


@router.put("/employees/{id}", tags=["employees"])
def put_employee(id: int, p: s.EmployeeIn, ctx: Ctx = Depends(require("employees:write"))):
    ms = _emp_row(ctx, id)
    _check_role(p.role, p.branch_id, ctx)
    if ms.user_id == ctx.user.id and (p.role != ms.role or p.status != "active"):
        raise HTTPException(403, "You cannot change your own role or status")
    if ms.role == "owner" and p.role != "owner":
        owners = ctx.db.scalar(select(func.count()).select_from(m.Membership).where(
            m.Membership.business_id == ctx.business_id, m.Membership.role == "owner", m.Membership.status == "active"))
        if owners <= 1:
            raise HTTPException(409, "A business needs at least one owner")
    ms.role, ms.branch_id, ms.employee_code, ms.status = p.role, p.branch_id, p.employee_code, p.status
    ms.user.name, ms.user.phone = p.name, p.phone
    if p.password:
        ms.user.password_hash = hash_password(p.password)
    audit(ctx, "employee.update", "user", id, {"role": p.role})
    ctx.db.commit()
    return _emp(ms)


@router.delete("/employees/{id}", tags=["employees"])
def del_employee(id: int, ctx: Ctx = Depends(require("employees:write"))):
    ms = _emp_row(ctx, id)
    if ms.user_id == ctx.user.id:
        raise HTTPException(403, "You cannot deactivate yourself")
    ms.status = "inactive"
    audit(ctx, "employee.deactivate", "user", id)
    ctx.db.commit()
    return {"ok": True}


# ---------------- categories ----------------
@router.get("/categories", tags=["categories"])
def list_categories(ctx: Ctx = Depends(require("products:read"))):
    rows = ctx.db.execute(select(m.Category, func.count(m.Product.id)).outerjoin(
        m.Product, (m.Product.category_id == m.Category.id) & (m.Product.status == "active"))
        .where(m.Category.business_id == ctx.business_id).group_by(m.Category.id).order_by(m.Category.name)).all()
    return [{**to_dict(c), "product_count": n} for c, n in rows]


@router.post("/categories", status_code=201, tags=["categories"])
def create_category(p: s.CategoryIn, ctx: Ctx = Depends(require("products:write"))):
    if p.parent_id:
        get_owned(ctx.db, m.Category, p.parent_id, ctx.business_id, "Parent category")
    c = m.Category(business_id=ctx.business_id, **p.model_dump())
    ctx.db.add(c)
    _commit(ctx.db, "category")
    return to_dict(c)


@router.put("/categories/{id}", tags=["categories"])
def put_category(id: int, p: s.CategoryIn, ctx: Ctx = Depends(require("products:write"))):
    c = get_owned(ctx.db, m.Category, id, ctx.business_id, "Category")
    if p.parent_id == id:
        raise HTTPException(422, "A category cannot be its own parent")
    for k, v in p.model_dump().items():
        setattr(c, k, v)
    _commit(ctx.db, "category")
    return to_dict(c)


@router.delete("/categories/{id}", tags=["categories"])
def del_category(id: int, ctx: Ctx = Depends(require("products:write"))):
    c = get_owned(ctx.db, m.Category, id, ctx.business_id, "Category")
    if ctx.db.scalar(select(func.count()).select_from(m.Product).where(m.Product.category_id == id)):
        raise HTTPException(409, "Category has products; move or archive them first")
    ctx.db.delete(c)
    _commit(ctx.db, "category")
    return {"ok": True}


# ---------------- products ----------------
def _check_refs(ctx, p: s.ProductIn):
    if p.category_id:
        get_owned(ctx.db, m.Category, p.category_id, ctx.business_id, "Category")
    if p.supplier_id:
        get_owned(ctx.db, m.Supplier, p.supplier_id, ctx.business_id, "Supplier")


def _prod(row, extra=None) -> dict:
    d = to_dict(row)
    d.update(extra or {})
    return d


@router.get("/products", tags=["products"])
def list_products(ctx: Ctx = Depends(require("products:read")), q: str | None = None, category_id: int | None = None,
                  status: str | None = "active", branch_id: int | None = None, in_stock: bool = False,
                  sort: str = "name", order: str = "asc", page_no: int = Query(1, alias="page"), page_size: int = 25):
    db = ctx.db
    branch_id = ctx.resolve_branch(branch_id)
    if branch_id:
        stock = (select(m.InventoryBalance.product_id.label("pid"), m.InventoryBalance.quantity_on_hand.label("qty"))
                 .where(m.InventoryBalance.branch_id == branch_id).subquery())
    else:
        stock = (select(m.InventoryBalance.product_id.label("pid"), func.sum(m.InventoryBalance.quantity_on_hand).label("qty"))
                 .where(m.InventoryBalance.business_id == ctx.business_id).group_by(m.InventoryBalance.product_id).subquery())
    qy = select(m.Product, func.coalesce(stock.c.qty, 0).label("available")).outerjoin(stock, stock.c.pid == m.Product.id).where(
        m.Product.business_id == ctx.business_id)
    if status:
        qy = qy.where(m.Product.status == status)
    if category_id:
        qy = qy.where(m.Product.category_id == category_id)
    if q:
        like = f"%{q}%"
        qy = qy.where(or_(m.Product.name.ilike(like), m.Product.sku.ilike(like), m.Product.barcode == q, m.Product.brand.ilike(like)))
    if in_stock:
        qy = qy.where(func.coalesce(stock.c.qty, 0) > 0)
    cols = {"name": m.Product.name, "sku": m.Product.sku, "price": m.Product.selling_price, "cost": m.Product.cost_price,
            "stock": func.coalesce(stock.c.qty, 0)}
    col = cols.get(sort, m.Product.name)
    qy = qy.order_by(col.desc() if order == "desc" else col.asc(), m.Product.id)
    size = min(200, max(1, page_size))
    total = db.scalar(select(func.count()).select_from(qy.order_by(None).subquery()))
    rows = db.execute(qy.limit(size).offset((max(1, page_no) - 1) * size)).all()
    return {"items": [_prod(p, {"available": int(a)}) for p, a in rows], "total": total, "page": page_no, "page_size": size}


@router.get("/products/barcode/{barcode}", tags=["products"])
def by_barcode(barcode: str, branch_id: int | None = None, ctx: Ctx = Depends(require("products:read"))):
    p = ctx.db.scalars(select(m.Product).where(m.Product.business_id == ctx.business_id, m.Product.status == "active",
                                              or_(m.Product.barcode == barcode, m.Product.sku == barcode))).first()
    if not p:
        raise HTTPException(404, "No product with that barcode")
    branch_id = ctx.resolve_branch(branch_id)
    avail = 0
    if branch_id:
        avail = ctx.db.scalar(select(m.InventoryBalance.quantity_on_hand).where(
            m.InventoryBalance.branch_id == branch_id, m.InventoryBalance.product_id == p.id)) or 0
    return _prod(p, {"available": avail})


@router.get("/products/export", tags=["products"])
def export_products(ctx: Ctx = Depends(require("products:read"))):
    rows = ctx.db.execute(select(m.Product, m.Category.name).outerjoin(m.Category, m.Category.id == m.Product.category_id)
                          .where(m.Product.business_id == ctx.business_id).order_by(m.Product.sku)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    for p, cat in rows:
        w.writerow([p.name, p.sku, p.barcode or "", cat or "", p.brand or "", p.unit, p.hsn_code or "", p.cost_price,
                    p.selling_price, p.tax_rate, p.min_stock, p.reorder_qty])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=products.csv"})


CSV_COLS = ["name", "sku", "barcode", "category", "brand", "unit", "hsn_code", "cost_price", "selling_price", "tax_rate",
            "min_stock", "reorder_qty"]


@router.post("/products/import", tags=["products"])
async def import_products(file: UploadFile = File(...), ctx: Ctx = Depends(require("products:write"))):
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise HTTPException(413, "CSV too large (2 MB max)")
    try:
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception:
        raise HTTPException(422, "Could not read CSV (UTF-8 expected)")
    created, errors = 0, []
    cats = {c.name.lower(): c for c in ctx.db.scalars(select(m.Category).where(m.Category.business_id == ctx.business_id))}
    for n, r in enumerate(rows, start=2):
        try:
            data = {k: (r.get(k) or "").strip() for k in CSV_COLS}
            cat = None
            if data["category"]:
                cat = cats.get(data["category"].lower())
                if not cat:
                    cat = m.Category(business_id=ctx.business_id, name=data["category"])
                    ctx.db.add(cat)
                    ctx.db.flush()
                    cats[data["category"].lower()] = cat
            pin = s.ProductIn(name=data["name"], sku=data["sku"], barcode=data["barcode"] or None, brand=data["brand"] or None,
                              unit=data["unit"] or "pcs", hsn_code=data["hsn_code"] or None,
                              cost_price=D(data["cost_price"] or 0), selling_price=D(data["selling_price"] or 0),
                              tax_rate=D(data["tax_rate"] or 5), min_stock=int(data["min_stock"] or 5),
                              reorder_qty=int(data["reorder_qty"] or 20))
            with ctx.db.begin_nested():
                ctx.db.add(m.Product(business_id=ctx.business_id, category_id=cat.id if cat else None,
                                     **pin.model_dump(exclude={"opening_stock", "category_id", "supplier_id"})))
                ctx.db.flush()
            created += 1
        except Exception as e:  # row-level error: report and continue
            errors.append({"row": n, "error": str(e)[:160]})
    audit(ctx, "product.import", "product", None, {"created": created, "errors": len(errors)})
    ctx.db.commit()
    return {"created": created, "errors": errors}


@router.post("/products", status_code=201, tags=["products"])
def create_product(p: s.ProductIn, ctx: Ctx = Depends(require("products:write"))):
    _check_refs(ctx, p)
    d = p.model_dump(exclude={"opening_stock"})
    d["cost_price"], d["selling_price"] = q2(d["cost_price"]), q2(d["selling_price"])
    prod = m.Product(business_id=ctx.business_id, **d)
    ctx.db.add(prod)
    _commit_flush(ctx.db)
    for bid, qty in (p.opening_stock or {}).items():
        if qty > 0:
            get_owned(ctx.db, m.Branch, bid, ctx.business_id, "Branch")
            ctx.check_branch(bid)
            apply_movement(ctx.db, business_id=ctx.business_id, branch_id=bid, product_id=prod.id, qty_change=qty,
                           movement_type="opening_stock", user_id=ctx.user.id, reason="Opening stock", unit_cost=prod.cost_price)
    audit(ctx, "product.create", "product", prod.id, {"sku": prod.sku})
    ctx.db.commit()
    return to_dict(prod)


def _commit_flush(db):
    try:
        db.flush()
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(409, "Duplicate SKU or barcode in this business")


@router.get("/products/{id}", tags=["products"])
def get_product(id: int, ctx: Ctx = Depends(require("products:read"))):
    p = get_owned(ctx.db, m.Product, id, ctx.business_id, "Product")
    q = select(m.InventoryBalance, m.Branch.name).join(m.Branch, m.Branch.id == m.InventoryBalance.branch_id).where(
        m.InventoryBalance.product_id == id)
    q = ctx.scope(q, m.InventoryBalance.branch_id)
    stock = [{"branch_id": b.branch_id, "branch": n, "quantity_on_hand": b.quantity_on_hand} for b, n in ctx.db.execute(q)]
    return _prod(p, {"stock": stock})


@router.put("/products/{id}", tags=["products"])
def put_product(id: int, p: s.ProductIn, ctx: Ctx = Depends(require("products:write"))):
    prod = get_owned(ctx.db, m.Product, id, ctx.business_id, "Product")
    _check_refs(ctx, p)
    for k, v in p.model_dump(exclude={"opening_stock"}).items():
        setattr(prod, k, q2(v) if k in ("cost_price", "selling_price") else v)
    audit(ctx, "product.update", "product", id)
    try:
        ctx.db.commit()
    except IntegrityError:
        ctx.db.rollback()
        raise HTTPException(409, "Duplicate SKU or barcode in this business")
    return to_dict(prod)


@router.delete("/products/{id}", tags=["products"])
def archive_product(id: int, ctx: Ctx = Depends(require("products:write"))):
    prod = get_owned(ctx.db, m.Product, id, ctx.business_id, "Product")
    prod.status = "archived"  # never hard delete: sales and ledger rows reference it
    audit(ctx, "product.archive", "product", id)
    ctx.db.commit()
    return {"ok": True}


ALLOWED_IMG = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


@router.post("/products/{id}/image", tags=["products"])
async def upload_image(id: int, file: UploadFile = File(...), ctx: Ctx = Depends(require("products:write"))):
    prod = get_owned(ctx.db, m.Product, id, ctx.business_id, "Product")
    ext = ALLOWED_IMG.get(file.content_type or "")
    data = await file.read()
    if not ext or len(data) > 1_500_000:
        raise HTTPException(422, "Upload a JPEG/PNG/WebP image up to 1.5 MB")
    os.makedirs(cfg.storage_path, exist_ok=True)
    name = f"{ctx.business_id}-{uuid.uuid4().hex}{ext}"  # server-generated name: no path traversal
    with open(os.path.join(cfg.storage_path, name), "wb") as f:
        f.write(data)
    prod.image_url = f"/uploads/{name}"
    ctx.db.commit()
    return {"image_url": prod.image_url}


# ---------------- customers / suppliers ----------------
def _party_crud(model, path: str, read: str, write: str, prefix: str, extra_fields: tuple):
    def fields(p: s.PartyIn) -> dict:
        d = {k: getattr(p, k) for k in ("name", "phone", "email", "address", "gstin", "status") + extra_fields}
        return {k: v for k, v in d.items() if v is not None or k in ("phone", "email", "address", "gstin")}

    @router.get(f"/{path}", tags=[path], name=f"list_{path}")
    def lst(ctx: Ctx = Depends(require(read)), q: str | None = None, status: str | None = None,
            page_no: int = Query(1, alias="page"), page_size: int = 25):
        qy = select(model).where(model.business_id == ctx.business_id)
        if q:
            qy = qy.where(or_(model.name.ilike(f"%{q}%"), model.phone.ilike(f"%{q}%"), model.code.ilike(f"%{q}%")))
        if status:
            qy = qy.where(model.status == status)
        return page(ctx.db, qy, {"page": page_no, "page_size": page_size}, order=model.name)

    @router.post(f"/{path}", status_code=201, tags=[path], name=f"create_{path}")
    def create(p: s.PartyIn, ctx: Ctx = Depends(require(write))):
        code = p.code or f"{prefix}-{(ctx.db.scalar(select(func.count()).select_from(model).where(model.business_id == ctx.business_id)) or 0) + 1:04d}"
        obj = model(business_id=ctx.business_id, code=code, **fields(p))
        ctx.db.add(obj)
        _commit(ctx.db, path[:-1])
        audit(ctx, f"{path[:-1]}.create", path[:-1], obj.id)
        ctx.db.commit()
        return to_dict(obj)

    @router.put(f"/{path}/{{id}}", tags=[path], name=f"update_{path}")
    def update(id: int, p: s.PartyIn, ctx: Ctx = Depends(require(write))):
        obj = get_owned(ctx.db, model, id, ctx.business_id, path[:-1].title())
        for k, v in fields(p).items():
            setattr(obj, k, v)
        if p.code:
            obj.code = p.code
        _commit(ctx.db, path[:-1])
        return to_dict(obj)

    @router.delete(f"/{path}/{{id}}", tags=[path], name=f"delete_{path}")
    def delete(id: int, ctx: Ctx = Depends(require(write))):
        obj = get_owned(ctx.db, model, id, ctx.business_id, path[:-1].title())
        obj.status = "inactive"
        ctx.db.commit()
        return {"ok": True}


_party_crud(m.Customer, "customers", "customers:read", "customers:write", "CUST", ("customer_type",))
_party_crud(m.Supplier, "suppliers", "suppliers:read", "suppliers:write", "SUP", ("contact_person", "payment_terms", "lead_time_days"))


@router.get("/customers/{id}", tags=["customers"])
def get_customer(id: int, ctx: Ctx = Depends(require("customers:read"))):
    c = get_owned(ctx.db, m.Customer, id, ctx.business_id, "Customer")
    q = select(m.Sale).where(m.Sale.customer_id == id).order_by(m.Sale.sold_at.desc()).limit(25)
    q = ctx.scope(q, m.Sale.branch_id)
    sales = ctx.db.scalars(q).all()
    spent, due = ctx.db.execute(select(func.coalesce(func.sum(m.Sale.grand_total), 0),
                                       func.coalesce(func.sum(m.Sale.grand_total - m.Sale.amount_paid), 0))
                                .where(m.Sale.customer_id == id)).one()
    return {**to_dict(c), "total_spent": spent, "outstanding_balance": due,
            "history": [{"id": x.id, "invoice_no": x.invoice_no, "sold_at": x.sold_at, "grand_total": x.grand_total,
                         "payment_status": x.payment_status} for x in sales]}


@router.get("/suppliers/{id}", tags=["suppliers"])
def get_supplier(id: int, ctx: Ctx = Depends(require("suppliers:read"))):
    sp = get_owned(ctx.db, m.Supplier, id, ctx.business_id, "Supplier")
    pos = ctx.db.scalars(select(m.PurchaseOrder).where(m.PurchaseOrder.supplier_id == id).order_by(m.PurchaseOrder.id.desc()).limit(25)).all()
    billed = ctx.db.scalar(select(func.coalesce(func.sum(m.PurchaseOrder.total), 0)).where(
        m.PurchaseOrder.supplier_id == id, m.PurchaseOrder.status.in_(["approved", "partially_received", "received"])))
    paid = ctx.db.scalar(select(func.coalesce(func.sum(m.SupplierPayment.amount), 0)).where(m.SupplierPayment.supplier_id == id))
    return {**to_dict(sp), "total_purchased": billed, "total_paid": paid, "outstanding_balance": billed - paid,
            "history": [{"id": x.id, "po_number": x.po_number, "status": x.status, "total": x.total, "order_date": x.order_date} for x in pos]}
