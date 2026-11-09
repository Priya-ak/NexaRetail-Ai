import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect
from .api import auth, insight, masters, ops, stock_sales
from .core.config import settings
from .core.db import Base, engine
from . import models  # noqa: F401  (register tables)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Convenience for local SQLite: create tables if the DB is brand new. Use Alembic for PostgreSQL.
    if engine.dialect.name == "sqlite" and not inspect(engine).has_table("businesses"):
        Base.metadata.create_all(engine)
    os.makedirs(settings.storage_path, exist_ok=True)
    yield


app = FastAPI(title="NexaRetail ERP API", version="1.0.0", lifespan=lifespan,
              description="Multi-branch retail ERP: POS, inventory ledger, purchasing, transfers, analytics.")

origins = {settings.frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"}
app.add_middleware(CORSMiddleware, allow_origins=sorted(origins), allow_credentials=False, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):  # never leak internals
    return JSONResponse({"detail": "Internal server error"}, status_code=500, headers={"Access-Control-Allow-Origin": "*"})


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "database": engine.dialect.name, "demo_mode": settings.demo_mode, "ai_provider": settings.ai_provider}


app.include_router(auth.router)
app.include_router(masters.router)
app.include_router(stock_sales.router)
app.include_router(ops.purchases, prefix="/purchase-orders", tags=["purchase-orders"])
app.include_router(ops.purchases, prefix="/purchases", tags=["purchases"], include_in_schema=False)
app.include_router(ops.xfers, prefix="/stock/transfers", tags=["transfers"])
app.include_router(ops.finance, tags=["finance"])
app.include_router(ops.system, tags=["system"])
app.include_router(insight.analytics)
app.include_router(insight.aiapi)
app.include_router(insight.rep)
app.mount("/uploads", StaticFiles(directory=settings.storage_path, check_dir=False), name="uploads")
