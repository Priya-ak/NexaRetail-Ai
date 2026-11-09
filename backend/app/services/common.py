from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.inspection import inspect

D = Decimal
TWO = D("0.01")


def q2(v) -> Decimal:
    return D(str(v)).quantize(TWO, rounding=ROUND_HALF_UP)


def to_dict(obj, exclude: tuple = ()) -> dict:
    return {c.key: getattr(obj, c.key) for c in inspect(obj).mapper.column_attrs if c.key not in exclude}


def get_owned(db, model, id_, business_id, name: str | None = None):
    obj = db.get(model, id_) if id_ is not None else None
    if not obj or getattr(obj, "business_id", business_id) != business_id:
        raise HTTPException(404, f"{name or model.__name__} not found")
    return obj


def page(db, q, params: dict, serializer=to_dict, order=None):
    """Paginate a select(); returns {items,total,page,page_size}."""
    pg = max(1, int(params.get("page", 1)))
    size = min(200, max(1, int(params.get("page_size", 25))))
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    if order is not None:
        q = q.order_by(*order) if isinstance(order, (list, tuple)) else q.order_by(order)
    rows = db.scalars(q.limit(size).offset((pg - 1) * size)).unique().all()
    return {"items": [serializer(r) for r in rows], "total": total, "page": pg, "page_size": size}


def next_no(db, model, col, business_id: int, prefix: str, width: int = 5) -> str:
    last = db.scalar(select(col).where(model.business_id == business_id, col.like(f"{prefix}-%")).order_by(model.id.desc()).limit(1))
    n = 0
    if last:
        try:
            n = int(str(last).rsplit("-", 1)[-1])
        except ValueError:
            n = 0
    return f"{prefix}-{n + 1:0{width}d}"


def date_range(rng: str | None, start: date | None = None, end: date | None = None):
    """Return (start inclusive, end exclusive) datetimes for dashboard period filters."""
    today = date.today()
    rng = rng or "last30"
    if rng == "today":
        s, e = today, today
    elif rng == "yesterday":
        s = e = today - timedelta(days=1)
    elif rng == "last7":
        s, e = today - timedelta(days=6), today
    elif rng == "last30":
        s, e = today - timedelta(days=29), today
    elif rng == "this_month":
        s, e = today.replace(day=1), today
    elif rng == "last_month":
        e = today.replace(day=1) - timedelta(days=1)
        s = e.replace(day=1)
    elif rng == "custom" and start and end:
        s, e = start, end
    else:
        raise HTTPException(422, "Invalid date range")
    return datetime.combine(s, datetime.min.time()), datetime.combine(e + timedelta(days=1), datetime.min.time())
