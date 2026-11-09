# Architecture

```mermaid
flowchart TB
  subgraph Client
    W[Public site] --- APP[ERP app: dashboard, POS, inventory, purchases...]
  end
  APP -- "JSON + Bearer JWT" --> API
  subgraph API[FastAPI single process]
    R[Routers api/*] --> DEP[deps.py: auth, tenant, branch, permission]
    R --> SV[services: pos, inventory, purchasing, transfers, audit]
    R --> AN[analytics: stats, ai, reports]
    AN --> ML[ml/forecast.py - pure Python]
  end
  SV --> DB[(SQLite / PostgreSQL)]
  AN --> DB
```

**Layers.** `api/` (HTTP, validation, permissions) -> `services/` (transactions, business rules) -> `models.py`. Analytics is read-only SQL aggregation.

**Tenancy and access.** `deps.get_ctx` loads the user's active membership; `Ctx.business_id`, `role`, `branch_id` and permissions derive from it. Handlers fetch objects with `get_owned(db, Model, id, business_id)` (404 across tenants) and call `ctx.check_branch()` / `ctx.resolve_branch()` for branch-restricted users. Request schemas forbid unknown fields, so a client cannot inject `business_id` or prices.

**Transactions.** Checkout, returns, receiving and transfers run in one DB transaction; any HTTP error before `commit()` rolls everything back. Checkout is idempotent via a unique `(business_id, idempotency_key)`.

**Single process.** No workers, Redis or Celery. Login rate limiting is in-memory (per process).

**Scaling limits.** SQLite allows one writer at a time; PostgreSQL is recommended beyond a few concurrent tills. The in-memory rate limiter is not shared across processes.
