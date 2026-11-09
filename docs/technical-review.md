# Commercial and technical review (self-assessment)

Scores are my own judgement of this repository as built, not an external audit.

| Area | Weight | Score | Why |
|---|---:|---:|---|
| Business value and ROI | 20 | 13 | Covers the full retail loop (bill, stock, buy, transfer, return, report) with correct accounting rules. Missing for real shops: batch/expiry, FIFO costing, loyalty redemption, accounting export, statutory GST/e-invoice, hardware printer/scanner testing in a real store. |
| Architecture and scalability | 15 | 10 | Clean router/service split, tenant and branch scoping centralised, transactional services. Single process, in-memory rate limiter, SQLite single writer, no background jobs or caching, `list_sales` and the dashboard are the slowest queries (see performance.md). |
| AI/ML | 15 | 9 | Honest, explainable rules (insights, reorder point formula, back-tested forecast with baseline comparison). It is statistics, not machine learning; forecasting is store-level only and needs 21+ days of data. |
| Backend and database | 15 | 12 | 31+ tables, constraints, immutable ledger, idempotent checkout, Alembic migrations, verified on SQLite and PostgreSQL 16. Money is float on SQLite; ledger immutability is ORM-level, not DB triggers. |
| Frontend and UX | 10 | 7 | Consistent, responsive, role-aware UI with POS keyboard flow and receipts. No i18n, limited accessibility audit, no offline mode, no component library beyond hand-written primitives. |
| Security and reliability | 10 | 6 | Server-side RBAC, tenant isolation tests, password hashing, token revocation, rate limiting. Gaps below. |
| Testing and documentation | 10 | 8 | 46 backend tests (also run on PostgreSQL), 12 Playwright tests, benchmarks, docs and diagrams. No CI, no coverage measurement, no load test beyond a single-user benchmark. |
| Deployment and demonstration | 5 | 2 | Runs locally; hosted deployment was not performed (needs your accounts). |
| **Total** | **100** | **67** | |

## Review notes
- **Architecture:** tenant id always comes from the membership; objects are loaded with `get_owned`. Branch restriction is applied per endpoint via `Ctx` - easy to forget on a new endpoint, so new routes need a cross-branch test.
- **Inventory consistency:** every change goes through `apply_movement`; `/inventory/reconcile` and tests after each workflow confirm ledger = balances. Transfer shortages are written off on the transfer item (no stock movement, since goods already left the source).
- **POS transaction:** prices, tax and discount limits are server-side; stock check and payment rows commit atomically; repeated idempotency keys return the same invoice. Not covered: two tills selling the last unit simultaneously on SQLite beyond its single-writer lock (PostgreSQL uses `SELECT ... FOR UPDATE`; not stress-tested).
- **Security gaps:** tokens in `localStorage` (XSS exposure); no refresh tokens/MFA; no account lockout beyond rate limit; CSV import and uploads only size/type checked (no AV scan); audit log is not tamper-proof; secrets default to a dev value if `JWT_SECRET` is unset (the app does not refuse to start); no HTTPS/HSTS handling (host's job); Supabase Auth is not integrated.
- **Missing features:** Supabase Auth, email/SMS, PDF invoices (browser print only), image compression, batch/expiry, FIFO/average costing, multi-membership users, per-branch settings, purchase returns to suppliers.
- **Scalability:** fine for a handful of branches and tens of thousands of sales on one machine; beyond that move to PostgreSQL, add pagination to heavy reports, precompute dashboard aggregates and add a job runner.
- **Production readiness:** not production-ready. Needs CI, secret enforcement, backups, monitoring, penetration test, and real-store pilot.
- **Potential clients:** single or few-branch clothing, footwear, accessories, general retail and small distributors; franchise groups wanting central visibility.
- **Commercial value:** a ₹2-5 lakh price is a handbook target, not something this repository justifies on its own. To support a paid customised implementation you would still need: onboarding/data migration from the client's existing system, GST-compliant invoicing and e-way/e-invoice integration if required, hardware (thermal printer/scanner) validation, user training and a support/SLA plan, hosting with backups, security review, and customer-specific workflows (batch/expiry, loyalty, tally/accounting export). Treat the price as a function of that customisation and support effort, to be validated with actual clients.
