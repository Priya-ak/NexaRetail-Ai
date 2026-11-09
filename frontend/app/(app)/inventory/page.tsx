"use client";
import { useState } from "react";
import { api, dt, errMsg, money, num } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Pager, Select, Stat, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Inventory() {
  const { can, me, branchId, branches } = useAuth();
  const toast = useToast();
  const branch = me?.branch_id ?? branchId;
  const [tab, setTab] = useState<"stock" | "movements">("stock");
  const [q, setQ] = useState("");
  const [st, setSt] = useState("");
  const [page, setPage] = useState(1);
  const [adj, setAdj] = useState<Any | null>(null);
  const [counted, setCounted] = useState("");
  const [reason, setReason] = useState("physical_count");
  const [notes, setNotes] = useState("");
  const [open, setOpen] = useState<Any | null>(null);
  const [oq, setOq] = useState("");

  const val = useLoad(() => api<Any>("/inventory/valuation", { params: { branch_id: branch || undefined } }), [branch]);
  const stock = useLoad(() => (tab === "stock" ? api<Any>("/inventory", { params: { q: q || undefined, stock_status: st || undefined, branch_id: branch || undefined, page, page_size: 15 } }) : Promise.resolve(null)), [tab, q, st, branch, page]);
  const mov = useLoad(() => (tab === "movements" ? api<Any>("/inventory/movements", { params: { branch_id: branch || undefined, page, page_size: 15 } }) : Promise.resolve(null)), [tab, branch, page]);

  const saveAdj = async () => {
    try { await api("/inventory/adjustments", { body: { branch_id: adj.branch_id, product_id: adj.product_id, counted_qty: Number(counted), reason, notes: notes || null } }); toast("Adjustment posted to the ledger"); setAdj(null); stock.reload(); val.reload(); }
    catch (e) { toast(errMsg(e), "err"); }
  };
  const saveOpen = async () => {
    try { await api("/inventory/opening-stock", { body: { branch_id: Number(open.branch_id), product_id: Number(open.product_id), quantity: Number(oq) } }); toast("Opening stock recorded"); setOpen(null); stock.reload(); val.reload(); }
    catch (e) { toast(errMsg(e), "err"); }
  };
  const products = useLoad(() => (open ? api<Any>("/products", { params: { page_size: 200 } }) : Promise.resolve(null)), [!!open]);
  const v = val.data;
  return (
    <>
      <PageHead title="Inventory" sub="Balances are derived from the stock movement ledger - every change leaves a trail" action={can("inventory:adjust") && <Button variant="outline" onClick={() => { setOpen({ branch_id: branch || branches[0]?.id || "", product_id: "" }); setOq(""); }}>Record opening stock</Button>} />
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-3">
        <Stat label="Units on hand" value={num(v?.total_units)} /><Stat label="Stock value (cost)" value={money(v?.total_cost_value)} /><Stat label="Stock value (retail)" value={money(v?.total_retail_value)} />
      </div>
      <div className="mb-3 flex gap-2">{(["stock", "movements"] as const).map((t) => <Button key={t} size="sm" variant={tab === t ? "primary" : "outline"} onClick={() => { setTab(t); setPage(1); }}>{t === "stock" ? "Stock levels" : "Movement history"}</Button>)}</div>
      <Card>
        {tab === "stock" ? <>
          <div className="mb-3 flex flex-wrap gap-2"><Input className="!w-56" placeholder="Search..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
            <Select className="!w-40" value={st} onChange={(e) => { setSt(e.target.value); setPage(1); }}><option value="">All levels</option><option value="low">Low</option><option value="out">Out of stock</option><option value="ok">Healthy</option></Select></div>
          <Table loading={stock.loading} rows={stock.data?.items || []} cols={[
            { key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "branch", label: "Branch" }, { key: "quantity_on_hand", label: "On hand", right: true },
            { key: "reorder_level", label: "Min", right: true }, { key: "stock_value", label: "Value", right: true, render: (r: Any) => money(r.stock_value) },
            { key: "status", label: "Status", render: (r: Any) => <Badge>{r.status}</Badge> },
            { key: "a", label: "", right: true, render: (r: Any) => can("inventory:adjust") && <Button size="sm" variant="outline" onClick={() => { setAdj(r); setCounted(String(r.quantity_on_hand)); setNotes(""); setReason("physical_count"); }}>Adjust</Button> },
          ]} />
          {stock.data && <Pager page={page} total={stock.data.total} size={15} onPage={setPage} />}
        </> : <>
          <Table loading={mov.loading} rows={mov.data?.items || []} cols={[
            { key: "created_at", label: "When", render: (r: Any) => dt(r.created_at) }, { key: "branch", label: "Branch" }, { key: "product", label: "Product" },
            { key: "movement_type", label: "Type", render: (r: Any) => <Badge tone="blue">{r.movement_type}</Badge> },
            { key: "quantity_change", label: "Change", right: true, render: (r: Any) => <span className={r.quantity_change < 0 ? "text-red-600" : "text-emerald-600"}>{r.quantity_change > 0 ? "+" : ""}{r.quantity_change}</span> },
            { key: "balance_after", label: "Balance", right: true }, { key: "reason", label: "Reason" }, { key: "user", label: "User" },
          ]} />
          {mov.data && <Pager page={page} total={mov.data.total} size={15} onPage={setPage} />}
        </>}
      </Card>
      <Modal open={!!adj} onClose={() => setAdj(null)} title={adj ? `Adjust ${adj.name} @ ${adj.branch}` : ""}>
        <div className="space-y-3"><p className="text-sm">System quantity: <b>{adj?.quantity_on_hand}</b></p>
          <Field label="Counted quantity"><Input type="number" min={0} value={counted} onChange={(e) => setCounted(e.target.value)} /></Field>
          <Field label="Reason"><Select value={reason} onChange={(e) => setReason(e.target.value)}>{["physical_count", "damaged", "expired", "lost", "data_correction", "opening_balance"].map((r) => <option key={r} value={r}>{r.replace("_", " ")}</option>)}</Select></Field>
          <Field label="Notes"><Input value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
          <p className="text-xs text-slate-500">Difference: {Number(counted) - (adj?.quantity_on_hand ?? 0)}. A new ledger movement is created; history is never overwritten.</p>
          <div className="flex justify-end"><Button onClick={saveAdj}>Post adjustment</Button></div></div>
      </Modal>
      <Modal open={!!open} onClose={() => setOpen(null)} title="Record opening stock">
        {open && <div className="space-y-3">
          <Field label="Branch"><Select value={open.branch_id} onChange={(e) => setOpen({ ...open, branch_id: e.target.value })}>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>
          <Field label="Product"><Select value={open.product_id} onChange={(e) => setOpen({ ...open, product_id: e.target.value })}><option value="">Select...</option>{products.data?.items.map((p: Any) => <option key={p.id} value={p.id}>{p.sku} - {p.name}</option>)}</Select></Field>
          <Field label="Quantity"><Input type="number" min={1} value={oq} onChange={(e) => setOq(e.target.value)} /></Field>
          <div className="flex justify-end"><Button onClick={saveOpen} disabled={!open.product_id || !oq}>Record</Button></div></div>}
      </Modal>
    </>
  );
}
