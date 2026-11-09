"use client";
import { useState } from "react";
import { Plus } from "lucide-react";
import { api, dt, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Select, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Transfers() {
  const { can, branches, me } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [from, setFrom] = useState(me?.branch_id ? String(me.branch_id) : "");
  const [to, setTo] = useState("");
  const [lines, setLines] = useState<{ product_id: string; quantity: string }[]>([{ product_id: "", quantity: "1" }]);
  const [recv, setRecv] = useState<Record<number, string>>({});
  const { data, loading, reload } = useLoad(() => api<Any>("/stock/transfers", { params: { page_size: 50 } }), []);
  const transit = useLoad(() => api<Any[]>("/inventory/in-transit"), []);
  const prods = useLoad(() => (open ? api<Any>("/products", { params: { page_size: 200, branch_id: from || undefined } }) : Promise.resolve(null)), [open, from]);
  const name = (id: number) => branches.find((b) => b.id === id)?.name ?? `#${id}`;
  const act = async (t: Any, a: string, body?: unknown) => { try { await api(`/stock/transfers/${t.id}/${a}`, { method: "POST", body }); toast(`Transfer ${a} done`); setRecv({}); reload(); transit.reload(); } catch (e) { toast(errMsg(e), "err"); } };
  const create = async () => {
    try { await api("/stock/transfers", { body: { from_branch_id: Number(from), to_branch_id: Number(to), items: lines.filter((l) => l.product_id).map((l) => ({ product_id: Number(l.product_id), quantity: Number(l.quantity) })) } }); toast("Transfer requested"); setOpen(false); reload(); }
    catch (e) { toast(errMsg(e), "err"); }
  };
  return (
    <>
      <PageHead title="Stock transfers" sub="Stock leaves the source on dispatch and only reaches the destination when received" action={can("transfers:write") && <Button onClick={() => setOpen(true)}><Plus size={16} /> New transfer</Button>} />
      {!!transit.data?.length && <Card title="In transit" className="mb-4"><Table rows={transit.data} cols={[{ key: "transfer_no", label: "Transfer" }, { key: "product", label: "Product" }, { key: "from_branch_id", label: "From", render: (r: Any) => name(r.from_branch_id) }, { key: "to_branch_id", label: "To", render: (r: Any) => name(r.to_branch_id) }, { key: "in_transit", label: "Qty", right: true }]} /></Card>}
      <div className="space-y-3">
        {loading && <div className="h-24 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />}
        {data?.items.map((t: Any) => (
          <Card key={t.id} title={`${t.transfer_no}  -  ${name(t.from_branch_id)} to ${name(t.to_branch_id)}`} action={<Badge>{t.status}</Badge>}>
            <p className="mb-2 text-xs text-slate-500">Created {dt(t.created_at)}{t.dispatched_at ? ` - dispatched ${dt(t.dispatched_at)}` : ""}{t.received_at ? ` - received ${dt(t.received_at)}` : ""}</p>
            <Table rows={t.items} cols={[{ key: "product_id", label: "Product #" }, { key: "quantity", label: "Requested", right: true }, { key: "dispatched_qty", label: "Dispatched", right: true }, { key: "received_qty", label: "Received", right: true },
              ...(["dispatched", "partially_received"].includes(t.status) && can("transfers:write") ? [{ key: "r", label: "Receive now", render: (i: Any) => <Input type="number" min={0} max={i.in_transit} className="!w-20 !py-1" value={recv[i.id] ?? ""} onChange={(e) => setRecv({ ...recv, [i.id]: e.target.value })} /> }] : [])]} />
            <div className="mt-3 flex flex-wrap gap-2">
              {t.status === "requested" && can("transfers:approve") && <><Button size="sm" onClick={() => act(t, "approve")}>Approve</Button><Button size="sm" variant="danger" onClick={() => act(t, "reject")}>Reject</Button></>}
              {["requested", "approved"].includes(t.status) && can("transfers:write") && <Button size="sm" variant="outline" onClick={() => act(t, "cancel")}>Cancel</Button>}
              {t.status === "approved" && can("transfers:approve") && <Button size="sm" onClick={() => act(t, "dispatch")}>Dispatch</Button>}
              {["dispatched", "partially_received"].includes(t.status) && can("transfers:approve") && <Button size="sm" variant="danger" onClick={() => { const reason = prompt("Write off the remaining in-transit units as lost? Enter a reason:"); if (reason) act(t, "write-off", { reason }); }}>Write off shortage</Button>}
              {["dispatched", "partially_received"].includes(t.status) && can("transfers:write") && <Button size="sm" onClick={() => act(t, "receive", { items: t.items.map((i: Any) => ({ item_id: i.id, received_qty: Number(recv[i.id] ?? i.in_transit) })) })}>Confirm receipt</Button>}
            </div>
          </Card>))}
        {!loading && !data?.items.length && <p className="py-10 text-center text-sm text-slate-500">No transfers yet.</p>}
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Request stock transfer">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="From"><Select value={from} disabled={false} onChange={(e) => setFrom(e.target.value)}><option value="">Select...</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>
          <Field label="To"><Select value={to} onChange={(e) => setTo(e.target.value)}><option value="">Select...</option>{branches.filter((b) => String(b.id) !== from).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select></Field>
        </div>
        <div className="mt-3 space-y-2">{lines.map((l, i) => (
          <div key={i} className="grid grid-cols-[1fr_90px] gap-2">
            <Select value={l.product_id} onChange={(e) => setLines(lines.map((x, k) => k === i ? { ...x, product_id: e.target.value } : x))}><option value="">Product...</option>{prods.data?.items.map((p: Any) => <option key={p.id} value={p.id}>{p.name} ({p.available} at source)</option>)}</Select>
            <Input type="number" min={1} value={l.quantity} onChange={(e) => setLines(lines.map((x, k) => k === i ? { ...x, quantity: e.target.value } : x))} /></div>))}
          <Button size="sm" variant="outline" onClick={() => setLines([...lines, { product_id: "", quantity: "1" }])}>+ Add product</Button></div>
        <div className="mt-4 flex justify-end"><Button onClick={create} disabled={!from || !to || !lines.some((l) => l.product_id)}>Request transfer</Button></div>
      </Modal>
    </>
  );
}
