# API

Interactive docs: `http://localhost:8000/docs` (OpenAPI). All endpoints except `/auth/register|login|forgot-password|reset-password` and `/health` need `Authorization: Bearer <token>`. Errors are `{"detail": "..."}` (422 lists field errors). Lists accept `page` and `page_size` (max 200) and return `{items,total,page,page_size}`. Request bodies are validated by Pydantic and reject unknown fields; responses are serialised from the ORM (not separate response models), so OpenAPI shows request schemas in detail only.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register, /login, /logout, /forgot-password, /reset-password, /google`, `GET /auth/me, /auth/config` |
| Business | `GET/PUT /business`, `GET/PUT /business/settings` |
| Branches | `GET/POST /branches`, `GET/PUT/DELETE /branches/{id}` (delete = deactivate) |
| Employees | `GET/POST /employees`, `GET/PUT/DELETE /employees/{id}` |
| Catalogue | `/categories`, `/products` (+ `/products/barcode/{code}`, `/products/import`, `/products/export`, `/products/{id}/image`), `/customers`, `/suppliers` |
| Inventory | `GET /inventory`, `/inventory/{product_id}`, `/low-stock`, `/movements`, `/valuation`, `/in-transit`, `/reconcile`; `GET/POST /inventory/adjustments`; `POST /inventory/opening-stock` |
| Sales | `POST /sales`, `GET /sales`, `GET /sales/{id}`, `/sales/{id}/receipt`, `POST/GET /sales/{id}/returns`, `GET /returns` |
| Purchasing | `/purchase-orders` (alias `/purchases`): list/create/get/put, `POST /{id}/submit, /approve, /cancel, /receive` |
| Transfers | `/stock/transfers`: list/create/get, `POST /{id}/approve, /reject, /cancel, /dispatch, /receive` |
| Finance | `GET/POST /payments`, `GET /payments/{id}` (customer payments against invoices), `GET/POST /supplier-payments`, `/expenses`, `/expense-categories` |
| Analytics | `GET /analytics/overview, /sales, /products, /branches, /inventory, /profit` (params `rng`, `start`, `end`, `branch_id`) |
| AI | `GET /ai/insights, /sales-trends, /reorder-suggestions, /daily-summary, /product-performance, /questions, /ask?question_id=` |
| Reports | `GET /reports` (catalogue), `GET /reports/{name}` (JSON), `GET /reports/export?name=` (xlsx). 19 names, e.g. `sales, inventory, low_stock, stock_movements, purchases, suppliers, customers, profit` |
| System | `GET /notifications`, `POST /notifications/{id}/read`, `/notifications/read-all`, `GET /audit-logs`, `GET /admin/overview`, `/admin/businesses` (super admin) |

`POST /sales` body: `{branch_id?, customer_id?, items:[{product_id, quantity, discount_pct}], payments:[{method, amount, reference?}], idempotency_key?}`. Prices and tax are never accepted from the client. Returns 201 (or 200 with `duplicate:true` for a repeated key).

## Google sign-in / sign-up
`POST /auth/google {credential, business_name?}` takes the Google Identity Services ID token. The backend verifies the RS256 signature against Google's published keys, the audience (`GOOGLE_CLIENT_ID`), issuer and expiry, and requires `email_verified`. It matches an existing user by Google subject, then by verified email (this is how employees created by an owner can use Google). A brand-new user must send `business_name`; otherwise the API answers `404 signup_required` and the UI asks for it. Returns `{access_token, created}`. `503` if `GOOGLE_CLIENT_ID` is unset; `409` if the email is already linked to another Google account. `GET /auth/config` returns the public client id so the login page can show the button.
