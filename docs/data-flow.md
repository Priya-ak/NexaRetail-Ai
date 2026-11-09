# Data flows

## POS checkout
```mermaid
sequenceDiagram
  participant UI as POS (browser)
  participant API as POST /sales
  participant DB
  UI->>API: branch, customer, [{product_id, qty, discount_pct}], payments, idempotency_key
  API->>DB: existing sale with this key? -> return it (duplicate=true)
  API->>API: check branch + discount limit; price from DB; tax/discount in Decimal
  API->>DB: insert sale + items (price/tax snapshot)
  API->>DB: ledger 'sale' movement per line (409 if stock < qty)
  API->>DB: payments (cash change handed back)
  API->>DB: COMMIT (or roll back everything)
  API-->>UI: receipt
```

## Inventory movement
```mermaid
flowchart LR
  E[Sale / Receipt / Return / Transfer / Adjustment] --> M[apply_movement]
  M --> L[(stock_movements, append-only)]
  M --> B[(inventory_balances)]
  L -. reconcile .-> B
```

## Purchase receiving
```mermaid
flowchart LR
  D[Draft] --> S[Submitted] --> A[Approved] --> P[Partially received] --> R[Received]
  A --> R
  D & S & A --> C[Cancelled]
```
Receiving posts `purchase_receipt` movements for accepted units only; damaged and missing units are recorded on the goods receipt and count as resolved for the PO.

## Stock transfer
```mermaid
flowchart LR
  Q[Requested] --> AP[Approved] --> DI[Dispatched: source -qty] --> PR[Partially received] --> RC[Received: destination +qty]
  DI --> RC
  Q --> RJ[Rejected]
  Q & AP --> CA[Cancelled]
```
