# Database ERD

31 tables (see `backend/app/models.py`; migration `backend/migrations/versions/0001_initial_schema.py`).

```mermaid
erDiagram
  businesses ||--o{ branches : has
  businesses ||--o{ business_memberships : has
  users ||--o{ business_memberships : joins
  branches ||--o{ business_memberships : "restricts (optional)"
  businesses ||--|| business_settings : configures
  businesses ||--o{ products : owns
  categories ||--o{ products : groups
  suppliers ||--o{ products : supplies
  products ||--o{ inventory_balances : "per branch"
  branches ||--o{ inventory_balances : holds
  products ||--o{ stock_movements : ledger
  branches ||--o{ stock_movements : ledger
  branches ||--o{ stock_transfers : "from/to"
  stock_transfers ||--|{ stock_transfer_items : contains
  suppliers ||--o{ purchase_orders : receives
  purchase_orders ||--|{ purchase_order_items : contains
  purchase_orders ||--o{ goods_receipts : fulfilled_by
  goods_receipts ||--|{ goods_receipt_items : contains
  suppliers ||--o{ supplier_payments : paid
  branches ||--o{ sales : at
  customers ||--o{ sales : buys
  sales ||--|{ sale_items : contains
  sales ||--o{ payments : paid_by
  sales ||--o{ sales_returns : returned_by
  sales_returns ||--|{ sales_return_items : contains
  expense_categories ||--o{ expenses : groups
  businesses ||--o{ notifications : raises
  businesses ||--o{ audit_logs : records
```
Supporting tables: `stock_adjustments`, `revoked_tokens`, `password_resets`.

Key constraints: `UNIQUE(business_id, sku)`, `UNIQUE(business_id, barcode)`, `UNIQUE(branch_id, product_id)` on balances, `UNIQUE(business_id, invoice_no)`, `UNIQUE(business_id, idempotency_key)`, checks for positive quantities/amounts, `from_branch_id != to_branch_id`. Roles are a code mapping, not a table. `branch_settings` was not needed.
