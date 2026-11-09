from datetime import date
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from ..analytics import ai, reports, stats
from ..core.deps import Ctx, require
from ..services.common import date_range

analytics = APIRouter(prefix="/analytics", tags=["analytics"])
aiapi = APIRouter(prefix="/ai", tags=["ai"])
rep = APIRouter(prefix="/reports", tags=["reports"])
dep = Depends(require("analytics:read"))


def _rng(rng, start, end):
    return date_range(rng, start, end)


@analytics.get("/overview")
def overview(rng: str = "last30", start: date | None = None, end: date | None = None, branch_id: int | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, start, end)
    return stats.overview(ctx, a, b, branch_id)


@analytics.get("/sales")
def sales(rng: str = "last30", start: date | None = None, end: date | None = None, branch_id: int | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, start, end)
    d = stats.sales_series(ctx, a, b, branch_id)
    return {"daily": d, "monthly": stats.monthly_series(d), "purchases": stats.purchase_trend(ctx, a, b, branch_id),
            "expenses": stats.expense_trend(ctx, a, b, branch_id), "returns": stats.return_trend(ctx, a, b, branch_id)}


@analytics.get("/products")
def products(rng: str = "last30", start: date | None = None, end: date | None = None, branch_id: int | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, start, end)
    return {**stats.product_performance(ctx, a, b, branch_id, 15), "categories": stats.category_performance(ctx, a, b, branch_id)}


@analytics.get("/branches")
def branches(rng: str = "last30", start: date | None = None, end: date | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, start, end)
    return stats.branch_comparison(ctx, a, b)


@analytics.get("/inventory")
def inventory(branch_id: int | None = None, ctx: Ctx = dep):
    return stats.inventory_status(ctx, branch_id)


@analytics.get("/profit")
def profit(rng: str = "last30", start: date | None = None, end: date | None = None, branch_id: int | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, start, end)
    return stats.profit(ctx, a, b, branch_id)


@aiapi.get("/insights")
def ai_insights(branch_id: int | None = None, ctx: Ctx = dep):
    return ai.insights(ctx, branch_id)


@aiapi.get("/sales-trends")
def ai_trends(branch_id: int | None = None, ctx: Ctx = dep):
    return ai.sales_forecast(ctx, branch_id)


@aiapi.get("/reorder-suggestions")
def ai_reorder(branch_id: int | None = None, include_ok: bool = False, ctx: Ctx = Depends(require("analytics:read", "inventory:read"))):
    return ai.reorder_suggestions(ctx, branch_id, include_ok)


@aiapi.get("/daily-summary")
def ai_daily(day: date | None = None, branch_id: int | None = None, ctx: Ctx = dep):
    return ai.daily_summary(ctx, day, branch_id)


@aiapi.get("/product-performance")
def ai_products(rng: str = "last30", branch_id: int | None = None, ctx: Ctx = dep):
    a, b = _rng(rng, None, None)
    return stats.product_performance(ctx, a, b, branch_id, 10)


@aiapi.get("/questions")
def ai_questions(ctx: Ctx = dep):
    return [{"id": k, "question": v} for k, v in ai.QUESTIONS.items()]


@aiapi.get("/ask")
def ai_ask(question_id: str, ctx: Ctx = dep):
    return ai.ask(ctx, question_id)


def _filters(start, end, branch_id, category_id, product_id, supplier_id, customer_id):
    return {"start": start, "end": end, "branch_id": branch_id, "category_id": category_id, "product_id": product_id,
            "supplier_id": supplier_id, "customer_id": customer_id}


@rep.get("")
def catalog(ctx: Ctx = Depends(require("reports:read"))):
    return [{"name": k, "title": v[0], "group": v[1]} for k, v in reports.REPORTS.items()
            if ctx.can(reports.GROUP_PERM[v[1]])]


@rep.get("/export")
def export(name: str, start: date | None = None, end: date | None = None, branch_id: int | None = None, category_id: int | None = None,
           product_id: int | None = None, supplier_id: int | None = None, customer_id: int | None = None,
           ctx: Ctx = Depends(require("reports:read"))):
    f = _filters(start, end, branch_id, category_id, product_id, supplier_id, customer_id)
    title, res = reports.build(ctx, name, f)
    data = reports.to_xlsx(ctx, title, res, f)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name.replace("-", "_")}_{date.today()}.xlsx"'})


@rep.get("/{name}")
def report(name: str, start: date | None = None, end: date | None = None, branch_id: int | None = None, category_id: int | None = None,
           product_id: int | None = None, supplier_id: int | None = None, customer_id: int | None = None,
           ctx: Ctx = Depends(require("reports:read"))):
    title, res = reports.build(ctx, name, _filters(start, end, branch_id, category_id, product_id, supplier_id, customer_id))
    return {"title": title, "headers": res.headers, "rows": reports.to_json(res.rows[:1000]), "total_rows": len(res.rows),
            "money_columns": sorted(res.money), "truncated": len(res.rows) > 1000}
