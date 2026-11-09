"use client";
import { useState } from "react";
import { api, dt, errMsg, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Pager, Select, Table, useLoad, useToast } from "@/components/ui";
import { Receipt, type ReceiptData } from "@/components/Receipt";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Sales() {
  const { can, me, branchId } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [rng, setRng] = useState("");
  const [page, setPage] = useState(1);
  const [rc, setRc] = useState<ReceiptData | null>(null);
  const [ret, setRet] = useState<{ sale: Any; receipt: ReceiptData } | null>(null);
  const branch = me?.branch_id ?? branchId;
  const { data, loading, reload } = useLoad(() => api<Any>("/sales", { params: { q: q || undefined, rng: rng || undefined, branch_id: branch || undefined, page, page_size: 15 } }), [q, rng, branch, page]);

  const open = async (id: number) => setRc(await api(`/sales/${id}/receipt`).catch((e) => { toast(errMsg(e), "err"); return null; }));
  const openReturn = async (id: number) => {
    try {
      const [sale, receipt] = await Promise.all([api<Any>(`/sales/${id}`), api<ReceiptData>(`/sales/${id}/receipt`)]);
      setRet({ sale, receipt });
    } catch (e) { toast(errMsg(e), "err"); }
  };
  return (
    <>
      <PageHead title="Sales & returns" sub="Invoice history. Original sales are never edited - returns are recorded against them." />
      <Card>
        <div className="mb-3 flex flex-wrap gap-2">
          <Input className="!w-56" placeholder="Invoice number..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
          <Select className="!w-40" value={rng} onChange={(e) => { setRng(e.target.value); setPage(1); }}>
            <option value="">All time</option><option value="today">Today</option><option value="last7">Last 7 days</option><option value="last30">Last 30 days</option><option value="this_month">This month</option>
          </Select>
        </div>
        <Table loading={loading} rows={data?.items || []} cols={[
          { key: "invoice_no", label: "Invoice" }, { key: "sold_at", label: "Date", render: (r: Any) => dt(r.sold_at) }, { key: "branch", label: "Branch" }, { key: "cashier", label: "Cashier" },
          { key: "customer", label: "Customer" }, { key: "grand_total", label: "Total", right: true, render: (r: Any) => money(r.grand_total) },
          { key: "payment_status", label: "Payment", render: (r: Any) => <Badge>{r.payment_status}</Badge> }, { key: "status", label: "Status", render: (r: Any) => <Badge>{r.status}</Badge> },
          { key: "a", label: "", right: true, render: (r: Any) => <span className="flex justify-end gap-1"><Button size="sm" variant="outline" onClick={() => open(r.id)}>Receipt</Button>{can("returns:process") && r.status !== "returned" && <Button size="sm" variant="ghost" onClick={() => openReturn(r.id)}>Return</Button>}</span> },
        ]} />
        {data && <Pager page={page} total={data.total} size={15} onPage={setPage} />}
      </Card>
      <Modal open={!!rc} onClose={() => setRc(null)} title="Receipt" wide>{rc && <Receipt r={rc} />}</Modal>
      <Modal open={!!ret} onClose={() => setRet(null)} title={ret ? `Return against ${ret.sale.invoice_no}` : ""} wide>{ret && <ReturnForm sale={ret.sale} onDone={() => { setRet(null); reload(); }} />}</Modal>
    </>
  );
}

function ReturnForm({ sale, onDone }: { sale: Any; onDone: () => void }) {
  const toast = useToast();
  const [qty, setQty] = useState<Record<number, number>>({});
  const [restock, setRestock] = useState<Record<number, boolean>>({});
  const [reason, setReason] = useState("");
  const [method, setMethod] = useState("cash");
  const submit = async () => {
    const items = Object.entries(qty).filter(([, q]) => q > 0).map(([id, q]) => ({ sale_item_id: Number(id), quantity: q, restock: !!restock[Number(id)] }));
    try { const r = await api<Any>(`/sales/${sale.id}/returns`, { body: { items, reason, refund_method: method } }); toast(`Return ${r.return_no}: refund ${money(r.refund_amount)}`); onDone(); }
    catch (e) { toast(errMsg(e), "err"); }
  };
  return (
    <div className="space-y-3">
      <Table rows={sale.items} cols={[
        { key: "name", label: "Item" }, { key: "quantity", label: "Sold", right: true }, { key: "returned_qty", label: "Returned", right: true },
        { key: "q", label: "Return qty", right: true, render: (i: Any) => <Input type="number" className="!w-20 !py-1" min={0} max={i.quantity - i.returned_qty} value={qty[i.id] ?? 0} onChange={(e) => setQty({ ...qty, [i.id]: Number(e.target.value) })} /> },
        { key: "r", label: "Restock?", render: (i: Any) => <label className="flex items-center gap-1 text-xs"><input type="checkbox" checked={!!restock[i.id]} onChange={(e) => setRestock({ ...restock, [i.id]: e.target.checked })} /> resellable</label> },
      ]} />
      <p className="text-xs text-slate-500">Leave &quot;resellable&quot; unticked for damaged goods - they will not be added back to available stock.</p>
      <div className="grid gap-3 sm:grid-cols-2"><Field label="Reason"><Input value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
        <Field label="Refund method"><Select value={method} onChange={(e) => setMethod(e.target.value)}>{["cash", "card", "upi", "bank_transfer"].map((m) => <option key={m}>{m}</option>)}</Select></Field></div>
      <div className="flex justify-end"><Button onClick={submit} disabled={reason.length < 2 || !Object.values(qty).some((q) => q > 0)}>Process return</Button></div>
    </div>
  );
}
