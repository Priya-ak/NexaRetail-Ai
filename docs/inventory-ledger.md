# Inventory ledger

`stock_movements` holds one signed row per stock change (`quantity_change`, `balance_after`, type, reference, reason, user, time). `inventory_balances.quantity_on_hand` is a materialised total updated in the same transaction by `services.inventory.apply_movement`; nothing else writes it.

Movement types: `opening_stock, purchase_receipt, sale, customer_return, transfer_out, transfer_in, adjustment_increase, adjustment_decrease, damage_wastage, correction`.

**Rules**
- Negative stock is rejected (HTTP 409) unless `allow_negative_stock` is enabled in settings.
- Ledger rows are immutable: SQLAlchemy `before_update`/`before_delete` listeners raise. Corrections are new rows (`correction`) with a reason and audit entry. (A direct SQL edit can still bypass this; add DB triggers in PostgreSQL if you need hard enforcement.)
- Damaged returns and damaged purchase units never create stock-in rows.
- Transfers: `transfer_out` at dispatch, `transfer_in` per received quantity; in-transit = dispatched - received.

**Reconciliation.** `GET /inventory/reconcile` (permission `inventory:adjust`) sums the ledger per branch/product and compares it with the balances; it returns `{consistent, mismatches}`. The automated tests call it after sales, returns, receipts and transfers.

**Valuation.** quantity on hand x current product cost price (no FIFO/average costing).
