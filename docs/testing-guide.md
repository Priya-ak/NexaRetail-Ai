# Testing

```bash
cd backend
.venv\Scripts\python -m pytest -q
```
Tests use a temporary SQLite file created in `tests/conftest.py`; each test registers a fresh business through the API (`make_world`) with two branches and one user per role, so tests are isolated and exercise real HTTP routes.

| File | Covers |
|---|---|
| `test_core.py` | auth, logout revocation, password reset, role permissions, tenant and branch isolation, super-admin boundaries, product rules, CSV, ledger immutability, reconciliation, low-stock |
| `test_pos_returns.py` | totals/tax, backend-only pricing, idempotent checkout, discount limits, split/credit payments, tax-inclusive pricing, invoice snapshots, returns and restock decisions |
| `test_purchasing_transfers.py` | PO workflow and approval rights, partial/over receipts, supplier payments, transfer workflow, in-transit stock |
| `test_analytics_reports.py` | KPI maths vs sales, profit with returns, reorder suggestions, insufficient-data behaviour, forecast baseline, 19 reports + xlsx, report permissions, notifications, audit |

Frontend: `npm run typecheck` and `npm run build`. Browser tests: `frontend/e2e/app.spec.ts` (13 Playwright tests, `npm run e2e`). PostgreSQL: `backend/scripts/pg_check.py`. Performance: `backend/scripts/benchmark.py`. Not covered: concurrent-user load tests.
