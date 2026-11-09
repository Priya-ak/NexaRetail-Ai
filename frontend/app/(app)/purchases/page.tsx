"use client";
import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { api, dt, errMsg, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Pager, Select, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Purchases() {
  const { can, me, branches } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [newOpen, setNewOpen] = useState(false);
  const [detail, setDetail] = useState<Any | null>(null);
  const { data, loading, reload } = useLoad(() => api<Any>("/purchase-orders", { params: { status: status || undefined, page, page_size: 15 } }), [status, page]);
  const show = async (id: number) => setDetail(await api(`/purchase-orders/${id}`).catch((e) => { toast(errMsg(e), "err"); return null; }));
  return (
    <>
      <PageHead title="Purchase orders" sub="Draft, submit, approve, then receive goods - stock only increases when goods are received" action={can("purchases:write") && <Button onClick={() => setNewOpen(true)}><Plus size={16} /> New PO</Button>} />
      <Card>
        <Select className="mb-3 !w-48" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["draft", "submitted", "approved", "partially_received", "received", "cancelled"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</Select>
        <Table loading={loading} rows={data?.items || []} onRow={(r: Any) => show(r.id)} cols={[
          { key: "po_number", label: "PO" }, { key: "order_date", label: "Date" }, { key: "supplier", label: "Supplier" }, { key: "branch", label: "Branch" },
          { key: "total", label: "Total", right: true, render: (r: Any) => money(r.total) }, { key: "status", label: "Status", render: (r: Any) => <Badge>{r.status}</Badge> },
          { key: "payment_status", label: "Payment", render: (r: Any) => <Badge>{r.payment_status}</Badge> }]} />
        {data && <Pager page={page} total={data.total} size={15} onPage={setPage} />}
      </Card>
      <NewPO open={newOpen} onClose={() => setNewOpen(false)} branches={branches} fixedBranch={me?.branch_id ?? null} onDone={() => { setNewOpen(false); reload(); }} />
      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail ? `${detail.po_number} - ${detail.supplier}` : ""} wide>{detail && <Detail po={detail} reload={() => { reload(); show(detail.id); }} />}</Modal>
    </>
  );
}

function NewPO({ open, onClose, branches, fixedBranch, onDone }: { open: boolean; onClose: () => void; branches: { id: number; name: string }[]; fixedBranch: number | null; onDone: () => void }) {
  const toast = useToast();
  const [sup, setSup] = useState("");
  const [br, setBr] = useState<string>(fixedBranch ? String(fixedBranch) : "");
  const [lines, setLines] = useState<{ product_id: string; quantity: string; unit_cost: string }[]>([{ product_id: "", quantity: "10", unit_cost: "" }]);
  const sups = useLoad(() => (open ? api<Any>("/suppliers", { params: { page_size: 200, status: "active" } }) : Promise.resolve(null)), [open]);
  const prods = useLoad(() => (open ? api<Any>("/products", { params: { page_size: 200 } }) : Promise.resolve(null)), [open]);
  const set = (i: number, p: object) => setLines(lines.map((l, k) => (k === i ? { ...l, ...p } : l)));
  const save = async () => {
    try {
      await api("/purchase-orders", { body: { supplier_id: Number(sup), branch_id: Number(br), items: lines.filter((l) => l.product_id).map((l) => ({ product_id: Number(l.product_id), quantity: Number(l.quantity), unit_cost: l.unit_cost ? Number(l.unit_cost) : null })) } });
      toast("Draft purchase order created"); onDone();
    } catch (e) { toast(errMsg(e), "err"); }
  };
  return (
    <Modal open={open} onClose={onClose} title="New purchase order" wide>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Supplier"><Select value={sup} onChange={(e) => setSup(e.target.value)}><option value="">Select...</option>{sups.data?.items.map((s: Any) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
        <Field label="Receiving branch"><Select value={br} disabled={!!fixedBranch} onChange={(e) => setBr(e.target.value)}><option value="">Select...</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>
      </div>
      <div className="mt-3 space-y-2">{lines.map((l, i) => (
        <div key={i} className="grid grid-cols-[1fr_90px_110px_auto] gap-2">
          <Select value={l.product_id} onChange={(e) => { const p = prods.data?.items.find((x: Any) => String(x.id) === e.target.value); set(i, { product_id: e.target.value, unit_cost: p ? String(p.cost_price) : "" }); }}><option value="">Product...</option>{prods.data?.items.map((p: Any) => <option key={p.id} value={p.id}>{p.sku} - {p.name}</option>)}</Select>
          <Input type="number" min={1} value={l.quantity} onChange={(e) => set(i, { quantity: e.target.value })} aria-label="Quantity" />
          <Input type="number" step="0.01" placeholder="Unit cost" value={l.unit_cost} onChange={(e) => set(i, { unit_cost: e.target.value })} />
          <Button variant="ghost" disabled={lines.length === 1} onClick={() => setLines(lines.filter((_, k) => k !== i))}><Trash2 size={14} /></Button>
        </div>))}
        <Button size="sm" variant="outline" onClick={() => setLines([...lines, { product_id: "", quantity: "10", unit_cost: "" }])}>+ Add item</Button></div>
      <div className="mt-4 flex justify-end"><Button onClick={save} disabled={!sup || !br || !lines.some((l) => l.product_id)}>Save draft</Button></div>
    </Modal>
  );
}

function Detail({ po, reload }: { po: Any; reload: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const [recv, setRecv] = useState<Record<number, { r: string; d: string; m: string }>>({});
  const [pay, setPay] = useState({ amount: "", method: "bank_transfer", reference: "" });
  const act = async (a: string) => { try { await api(`/purchase-orders/${po.id}/${a}`, { method: "POST" }); toast(`PO ${a} done`); reload(); } catch (e) { toast(errMsg(e), "err"); } };
  const receive = async () => {
    const items = Object.entries(recv).map(([id, v]) => ({ po_item_id: Number(id), received_qty: Number(v.r) || 0, damaged_qty: Number(v.d) || 0, missing_qty: Number(v.m) || 0 }));
    try { await api(`/purchase-orders/${po.id}/receive`, { body: { items } }); toast("Goods received - stock updated"); setRecv({}); reload(); } catch (e) { toast(errMsg(e), "err"); }
  };
  const doPay = async () => {
    try { await api("/supplier-payments", { body: { supplier_id: po.supplier_id, po_id: po.id, amount: Number(pay.amount), method: pay.method, reference: pay.reference || null } }); toast("Payment recorded"); setPay({ ...pay, amount: "" }); reload(); } catch (e) { toast(errMsg(e), "err"); }
  };
  const canRecv = ["approved", "partially_received"].includes(po.status) && can("purchases:receive");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm"><Badge>{po.status}</Badge><span>{po.branch}</span><span>{po.order_date}</span><span className="ml-auto font-semibold">{money(po.total)}</span><Badge>{po.payment_status}</Badge></div>
      <Table rows={po.items} cols={[
        { key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "quantity", label: "Ordered", right: true }, { key: "unit_cost", label: "Cost", right: true, render: (i: Any) => money(i.unit_cost) },
        { key: "received_qty", label: "Received", right: true }, { key: "damaged_qty", label: "Damaged", right: true }, { key: "outstanding", label: "Open", right: true },
        ...(canRecv ? [{ key: "in", label: "Receive now (ok / damaged / missing)", render: (i: Any) => (
          <span className="flex gap-1">{(["r", "d", "m"] as const).map((f) => <Input key={f} type="number" min={0} className="!w-16 !py-1" value={recv[i.id]?.[f] ?? ""} onChange={(e) => setRecv({ ...recv, [i.id]: Object.assign({ r: "", d: "", m: "" }, recv[i.id], { [f]: e.target.value }) })} />)}</span>) }] : []),
      ]} />
      <div className="flex flex-wrap gap-2">
        {po.status === "draft" && can("purchases:write") && <Button onClick={() => act("submit")}>Submit for approval</Button>}
        {po.status === "submitted" && can("purchases:approve") && <Button onClick={() => act("approve")}>Approve</Button>}
        {["draft", "submitted", "approved"].includes(po.status) && can("purchases:write") && <Button variant="danger" onClick={() => act("cancel")}>Cancel PO</Button>}
        {canRecv && <Button onClick={receive} disabled={!Object.keys(recv).length}>Confirm receipt</Button>}
      </div>
      {po.receipts.length > 0 && <p className="text-xs text-slate-500">Receipts: {po.receipts.map((g: Any) => `${g.grn_number} (${dt(g.received_at)})`).join(", ")}</p>}
      {can("payments:write") && ["approved", "partially_received", "received"].includes(po.status) && (
        <div className="grid gap-2 rounded-md border border-slate-200 p-3 sm:grid-cols-[1fr_1fr_1fr_auto] dark:border-slate-700">
          <Input type="number" placeholder={`Paid ${money(po.paid)}  - amount`} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />
          <Select value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>{["bank_transfer", "cash", "upi", "card", "cheque"].map((m) => <option key={m}>{m}</option>)}</Select>
          <Input placeholder="Reference" value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} /><Button onClick={doPay} disabled={!pay.amount}>Record payment</Button>
        </div>)}
    </div>
  );
}
