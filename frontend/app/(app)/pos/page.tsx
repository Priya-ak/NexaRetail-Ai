"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Camera, Minus, Plus, ScanBarcode, Search, Trash2 } from "lucide-react";
import { api, errMsg, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Select, useLoad, useToast } from "@/components/ui";
import { Receipt, type ReceiptData } from "@/components/Receipt";

type P = { id: number; name: string; sku: string; barcode: string | null; selling_price: number; tax_rate: number; available: number; image_url: string | null; category_id: number | null };
type Line = { p: P; quantity: number; discount_pct: number };
type Pay = { method: string; amount: string; reference: string };
type Settings = { prices_include_tax: boolean; gst_enabled: boolean; max_cashier_discount_pct: number };

export default function POS() {
  const { me, branchId, branches, can } = useAuth();
  const toast = useToast();
  const branch = me?.branch_id ?? branchId;
  const [q, setQ] = useState("");
  const [cat, setCat] = useState<number | "">("");
  const [cart, setCart] = useState<Line[]>([]);
  const [customer, setCustomer] = useState<number | "">("");
  const [payOpen, setPayOpen] = useState(false);
  const [pays, setPays] = useState<Pay[]>([{ method: "cash", amount: "", reference: "" }]);
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState<ReceiptData | null>(null);
  const [scanOpen, setScanOpen] = useState(false);
  const key = useRef<string>(crypto.randomUUID());
  const barcode = useRef<HTMLInputElement>(null);

  const cats = useLoad(() => api<{ id: number; name: string }[]>("/categories"), []);
  const custs = useLoad(() => api<{ items: { id: number; name: string; phone: string }[] }>("/customers", { params: { page_size: 200 } }), []);
  const settings = useLoad(() => api<Settings>("/business/settings"), []);
  const prods = useLoad(() => (branch ? api<{ items: P[] }>("/products", { params: { q: q || undefined, category_id: cat || undefined, branch_id: branch, page_size: 30 } }) : Promise.resolve({ items: [] as P[] })), [q, cat, branch]);

  useEffect(() => { barcode.current?.focus(); const f = (e: KeyboardEvent) => { if (e.key === "F2") { e.preventDefault(); barcode.current?.focus(); } }; window.addEventListener("keydown", f); return () => window.removeEventListener("keydown", f); }, []);

  const add = useCallback((p: P) => {
    setCart((c) => {
      const i = c.findIndex((l) => l.p.id === p.id);
      if (i >= 0) { const n = [...c]; if (n[i].quantity + 1 > p.available) { toast(`Only ${p.available} of ${p.name} in stock`, "err"); return c; } n[i] = { ...n[i], quantity: n[i].quantity + 1 }; return n; }
      if (p.available < 1) { toast(`${p.name} is out of stock`, "err"); return c; }
      return [...c, { p, quantity: 1, discount_pct: 0 }];
    });
  }, [toast]);

  const scan = useCallback(async (code: string) => {
    if (!code.trim() || !branch) return;
    try { add(await api<P>(`/products/barcode/${encodeURIComponent(code.trim())}`, { params: { branch_id: branch } })); }
    catch (e) { toast(errMsg(e), "err"); }
  }, [add, branch, toast]);

  // Client-side estimate only: the server recalculates every total at checkout.
  const totals = useMemo(() => {
    const s = settings.data;
    let sub = 0, tax = 0, disc = 0;
    cart.forEach((l) => {
      const gross = l.p.selling_price * l.quantity, d = gross * l.discount_pct / 100, after = gross - d, r = s?.gst_enabled === false ? 0 : l.p.tax_rate;
      disc += d;
      if (s?.prices_include_tax) { const t = after - after / (1 + r / 100); tax += t; sub += after - t; } else { sub += after; tax += after * r / 100; }
    });
    return { sub, tax, disc, total: sub + tax };
  }, [cart, settings.data]);

  const paid = pays.reduce((a, p) => a + (Number(p.amount) || 0), 0);
  const upd = (i: number, patch: Partial<Line>) => setCart((c) => c.map((l, k) => (k === i ? { ...l, ...patch } : l)));
  const openPay = () => { setPays([{ method: "cash", amount: totals.total.toFixed(2), reference: "" }]); setPayOpen(true); };

  const checkout = async () => {
    if (!branch) return toast("Select a branch first", "err");
    setBusy(true);
    try {
      const r = await api<{ receipt: ReceiptData }>("/sales", { body: {
        branch_id: branch, customer_id: customer || null, idempotency_key: key.current,
        items: cart.map((l) => ({ product_id: l.p.id, quantity: l.quantity, discount_pct: l.discount_pct })),
        payments: pays.filter((p) => Number(p.amount) > 0).map((p) => ({ method: p.method, amount: Number(p.amount), reference: p.reference || null })),
      } });
      setReceipt(r.receipt); setPayOpen(false); setCart([]); setCustomer(""); key.current = crypto.randomUUID(); prods.reload();
      toast("Sale completed");
    } catch (e) { toast(errMsg(e), "err"); } finally { setBusy(false); }
  };

  if (!branch) return <Card><p className="text-sm">Choose a branch from the selector in the top bar to start billing.</p></Card>;
  const maxDisc = can("sales:discount_any") ? 100 : Number(settings.data?.max_cashier_discount_pct ?? 10);

  return (
    <>
      <PageHead title="POS Billing" sub={`${branches.find((b) => b.id === branch)?.name ?? "Your branch"}  -  F2 focuses the barcode field`} />
      <div className="grid gap-4 lg:grid-cols-[1fr_420px]">
        <div className="space-y-3">
          <Card>
            <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
              <div className="relative"><ScanBarcode size={15} className="absolute left-3 top-3 text-slate-400" />
                <Input ref={barcode} className="pl-8" placeholder="Scan or type barcode / SKU, press Enter" onKeyDown={(e) => { if (e.key === "Enter") { scan(e.currentTarget.value); e.currentTarget.value = ""; } }} /></div>
              <div className="relative"><Search size={15} className="absolute left-3 top-3 text-slate-400" /><Input className="pl-8" placeholder="Search name, SKU, barcode..." value={q} onChange={(e) => setQ(e.target.value)} /></div>
              <Button variant="outline" onClick={() => setScanOpen(true)}><Camera size={15} /> Camera</Button>
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5">
              <button onClick={() => setCat("")} className={`rounded-full border px-3 py-1 text-xs ${cat === "" ? "bg-brand-600 text-white" : ""}`}>All</button>
              {cats.data?.map((c) => <button key={c.id} onClick={() => setCat(c.id)} className={`rounded-full border px-3 py-1 text-xs ${cat === c.id ? "bg-brand-600 text-white" : ""}`}>{c.name}</button>)}
            </div>
          </Card>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4">
            {prods.loading && [0, 1, 2, 3].map((i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />)}
            {prods.data?.items.map((p) => (
              <button key={p.id} disabled={p.available < 1} onClick={() => add(p)} className="rounded-lg border border-slate-200 bg-white p-3 text-left transition hover:border-brand-500 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900">
                <div className="line-clamp-2 text-sm font-medium">{p.name}</div>
                <div className="mt-1 text-xs text-slate-500">{p.sku}</div>
                <div className="mt-2 flex items-center justify-between"><span className="font-semibold">{money(p.selling_price)}</span><Badge tone={p.available < 1 ? "red" : p.available <= 5 ? "amber" : "green"}>{p.available} left</Badge></div>
              </button>
            ))}
            {!prods.loading && !prods.data?.items.length && <p className="col-span-full py-8 text-center text-sm text-slate-500">No products match.</p>}
          </div>
        </div>

        <Card title={`Cart (${cart.reduce((a, l) => a + l.quantity, 0)} items)`} className="h-fit lg:sticky lg:top-20">
          <Field label="Customer"><Select value={customer} onChange={(e) => setCustomer(e.target.value ? Number(e.target.value) : "")}><option value="">Walk-in customer</option>{custs.data?.items.map((c) => <option key={c.id} value={c.id}>{c.name} {c.phone}</option>)}</Select></Field>
          <div className="mt-3 max-h-[40vh] space-y-2 overflow-y-auto">
            {!cart.length && <p className="py-6 text-center text-sm text-slate-500">Scan or tap a product to begin.</p>}
            {cart.map((l, i) => (
              <div key={l.p.id} className="rounded-md border border-slate-200 p-2 text-sm dark:border-slate-700">
                <div className="flex justify-between gap-2"><span className="font-medium">{l.p.name}</span><button onClick={() => setCart(cart.filter((_, k) => k !== i))} aria-label="Remove"><Trash2 size={14} /></button></div>
                <div className="mt-1 flex items-center gap-2">
                  <Button size="sm" variant="outline" onClick={() => l.quantity > 1 ? upd(i, { quantity: l.quantity - 1 }) : setCart(cart.filter((_, k) => k !== i))}><Minus size={12} /></Button>
                  <span className="w-8 text-center tabular-nums">{l.quantity}</span>
                  <Button size="sm" variant="outline" onClick={() => l.quantity < l.p.available ? upd(i, { quantity: l.quantity + 1 }) : toast("Not enough stock", "err")}><Plus size={12} /></Button>
                  <span className="ml-auto text-xs text-slate-500">Disc %</span>
                  <Input className="!w-16 !py-1" type="number" min={0} max={maxDisc} value={l.discount_pct} onChange={(e) => upd(i, { discount_pct: Math.min(maxDisc, Math.max(0, Number(e.target.value) || 0)) })} />
                  <span className="w-20 text-right tabular-nums">{money(l.p.selling_price * l.quantity * (1 - l.discount_pct / 100))}</span>
                </div>
              </div>
            ))}
          </div>
          <dl className="mt-3 space-y-1 border-t border-slate-200 pt-3 text-sm dark:border-slate-700">
            <div className="flex justify-between"><dt>Subtotal (ex tax)</dt><dd>{money(totals.sub)}</dd></div>
            {totals.disc > 0 && <div className="flex justify-between"><dt>Discounts</dt><dd>-{money(totals.disc)}</dd></div>}
            <div className="flex justify-between"><dt>Tax</dt><dd>{money(totals.tax)}</dd></div>
            <div className="flex justify-between text-lg font-bold"><dt>Total</dt><dd>{money(totals.total)}</dd></div>
            <p className="text-xs text-slate-500">Estimate - the server recalculates the final amounts at checkout.</p>
          </dl>
          <Button size="lg" className="mt-3 w-full" disabled={!cart.length} onClick={openPay}>Complete sale</Button>
        </Card>
      </div>

      <Modal open={payOpen} onClose={() => setPayOpen(false)} title="Record payment">
        <p className="mb-3 text-sm text-slate-600">Payments are recorded as confirmed by you - cards and UPI are taken on your own terminal or app; NexaRetail does not process them.</p>
        <div className="space-y-2">{pays.map((p, i) => (
          <div key={i} className="grid grid-cols-[110px_1fr_1fr_auto] gap-2">
            <Select value={p.method} onChange={(e) => setPays(pays.map((x, k) => k === i ? { ...x, method: e.target.value } : x))}>{["cash", "card", "upi", "bank_transfer"].map((m) => <option key={m} value={m}>{m.replace("_", " ")}</option>)}</Select>
            <Input type="number" step="0.01" placeholder="Amount" value={p.amount} onChange={(e) => setPays(pays.map((x, k) => k === i ? { ...x, amount: e.target.value } : x))} />
            <Input placeholder="Reference" value={p.reference} onChange={(e) => setPays(pays.map((x, k) => k === i ? { ...x, reference: e.target.value } : x))} />
            <Button variant="ghost" onClick={() => setPays(pays.filter((_, k) => k !== i))} disabled={pays.length === 1}><Trash2 size={14} /></Button>
          </div>))}</div>
        <Button variant="outline" size="sm" className="mt-2" onClick={() => setPays([...pays, { method: "upi", amount: "", reference: "" }])}>+ Split payment</Button>
        <div className="mt-4 flex items-center justify-between text-sm"><span>Total (est.) {money(totals.total)}</span><span className={paid + 0.005 >= totals.total ? "text-emerald-600" : "text-amber-600"}>Tendered {money(paid)}{paid > totals.total ? ` - change ${money(paid - totals.total)}` : paid < totals.total ? " - short (credit needs a customer)" : ""}</span></div>
        <div className="mt-4 flex justify-end gap-2"><Button variant="outline" onClick={() => setPayOpen(false)}>Back</Button><Button disabled={busy} onClick={checkout}>{busy ? "Processing..." : "Confirm & bill"}</Button></div>
      </Modal>
      <Modal open={!!receipt} onClose={() => setReceipt(null)} title="Sale complete" wide>{receipt && <Receipt r={receipt} />}</Modal>
      <Modal open={scanOpen} onClose={() => setScanOpen(false)} title="Camera barcode scan"><CameraScan onCode={(c) => { setScanOpen(false); scan(c); }} /></Modal>
    </>
  );
}

function CameraScan({ onCode }: { onCode: (c: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const BD = (window as any).BarcodeDetector;
    if (!BD) { setErr("Camera scanning is not supported in this browser. Use a keyboard-style scanner or type the barcode."); return; }
    let stream: MediaStream | undefined, stop = false;
    const det = new BD();
    navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then((s) => {
      stream = s;
      if (video.current) { video.current.srcObject = s; video.current.play(); }
      const tick = async () => {
        if (stop || !video.current) return;
        try { const r = await det.detect(video.current); if (r[0]) { onCode(r[0].rawValue); return; } } catch { /* keep trying */ }
        setTimeout(tick, 250);
      };
      tick();
    }).catch(() => setErr("Camera permission denied or unavailable."));
    return () => { stop = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, [onCode]);
  return err ? <p className="text-sm text-red-600">{err}</p> : <video ref={video} className="w-full rounded-md bg-black" muted playsInline />;
}
