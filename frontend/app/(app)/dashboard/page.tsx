"use client";
import Link from "next/link";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, dt, money, num } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Input, PageHead, Select, Stat, Table, useLoad } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const COLORS = ["#2b59c3", "#0ea5a4", "#f59e0b", "#e11d48", "#7c3aed", "#64748b", "#16a34a", "#f97316"];
const RANGES = [["today", "Today"], ["yesterday", "Yesterday"], ["last7", "Last 7 days"], ["last30", "Last 30 days"], ["this_month", "This month"], ["last_month", "Last month"], ["custom", "Custom"]];

export default function Dashboard() {
  const { me, can, branchId } = useAuth();
  if (me?.is_super_admin && !me.business) return <AdminRedirect />;
  if (!can("analytics:read")) return <CashierHome />;
  return <Full branch={me?.branch_id ?? branchId} />;
}

function AdminRedirect() {
  if (typeof window !== "undefined") window.location.href = "/admin";
  return null;
}

function Full({ branch }: { branch: number | null }) {
  const { me, can } = useAuth();
  const [rng, setRng] = useState("last30");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const { data: d, loading, error } = useLoad(() => api<Any>("/analytics/overview", { params: { rng, start: rng === "custom" ? start : undefined, end: rng === "custom" ? end : undefined, branch_id: branch || undefined } }).catch((e) => { if (rng === "custom" && !(start && end)) return null; throw e; }), [rng, start, end, branch]);
  const title = me?.role === "branch_manager" ? "Branch dashboard" : me?.role === "inventory_manager" ? "Inventory dashboard" : me?.role === "accountant" ? "Finance dashboard" : "Business dashboard";
  const k = d?.kpis, inv = d?.inventory;
  return (
    <>
      <PageHead title={title} sub={d ? `${d.period.start} to ${d.period.end}` : undefined} action={<>
        <Select className="!w-40" value={rng} onChange={(e) => setRng(e.target.value)}>{RANGES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select>
        {rng === "custom" && <><Input type="date" className="!w-36" value={start} onChange={(e) => setStart(e.target.value)} /><Input type="date" className="!w-36" value={end} onChange={(e) => setEnd(e.target.value)} /></>}
      </>} />
      {error && <p className="mb-3 text-sm text-red-600">{error}</p>}
      {loading && !d && <div className="grid gap-3 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-slate-200 dark:bg-slate-800" />)}</div>}
      {d && k && inv && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {can("sales:read_all") && <><Stat label="Revenue (incl. tax)" value={money(k.revenue)} hint={`${num(k.transactions)} transactions`} />
              <Stat label="Avg. transaction" value={money(k.avg_ticket)} hint={`${money(k.refunds)} refunded`} /></>}
            {can("reports:finance") && <><Stat label="Gross profit (est.)" value={money(k.gross_profit)} hint="From product cost prices" tone={k.gross_profit < 0 ? "text-red-600" : ""} />
              <Stat label="Net profit (est.)" value={money(k.net_profit_estimate)} hint={`After ${money(k.expenses)} expenses`} tone={k.net_profit_estimate < 0 ? "text-red-600" : ""} /></>}
            {can("purchases:read") && <Stat label="Purchases ordered" value={money(k.purchases)} />}
            <Stat label="Products" value={num(inv.products)} hint={`${num(inv.units)} units on hand`} />
            <Stat label="Stock value (cost)" value={money(inv.stock_value)} />
            <Stat label="Low / out of stock" value={<span><span className="text-amber-600">{inv.low_stock}</span> / <span className="text-red-600">{inv.out_of_stock}</span></span>} hint="Branch-product combinations" />
            {can("purchases:read") && <><Stat label="Pending POs" value={d.pending.pending_purchase_orders} hint={`${d.pending.pending_receipts} awaiting goods`} /><Stat label="Open transfers" value={d.pending.pending_transfers} /></>}
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            {can("sales:read_all") && <Card title="Daily sales" className="lg:col-span-2"><div className="h-64"><ResponsiveContainer><LineChart data={d.sales_trend}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v) => v.slice(5)} /><YAxis tick={{ fontSize: 11 }} /><Tooltip formatter={(v) => money(v)} /><Line type="monotone" dataKey="revenue" stroke="#2b59c3" dot={false} strokeWidth={2} /></LineChart></ResponsiveContainer></div></Card>}
            <Card title="Inventory status"><div className="h-64"><ResponsiveContainer><PieChart><Pie data={inv.chart} dataKey="value" nameKey="name" innerRadius={50} outerRadius={80}>{inv.chart.map((_: Any, i: number) => <Cell key={i} fill={["#16a34a", "#f59e0b", "#e11d48"][i]} />)}</Pie><Tooltip /><Legend /></PieChart></ResponsiveContainer></div></Card>
          </div>
          {can("sales:read_all") && <div className="grid gap-4 lg:grid-cols-3">
            {d.branches.length > 0 && <Card title="Branch comparison"><div className="h-60"><ResponsiveContainer><BarChart data={d.branches}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="branch" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip formatter={(v) => money(v)} /><Bar dataKey="revenue" fill="#2b59c3" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>}
            <Card title="Category performance"><div className="h-60"><ResponsiveContainer><PieChart><Pie data={d.categories} dataKey="revenue" nameKey="category" outerRadius={80}>{d.categories.map((_: Any, i: number) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}</Pie><Tooltip formatter={(v) => money(v)} /><Legend /></PieChart></ResponsiveContainer></div></Card>
            <Card title="Monthly revenue"><div className="h-60"><ResponsiveContainer><BarChart data={d.monthly}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="month" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip formatter={(v) => money(v)} /><Bar dataKey="revenue" fill="#0ea5a4" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>
          </div>}
          <div className="grid gap-4 lg:grid-cols-2">
            <Card title="Top-selling products"><Table cols={[{ key: "name", label: "Product" }, { key: "units", label: "Units", right: true }, { key: "revenue", label: "Revenue", right: true, render: (r: Any) => money(r.revenue) }]} rows={d.top_products} empty="No sales in this period." /></Card>
            <Card title="Slow-moving (in stock)"><Table cols={[{ key: "name", label: "Product" }, { key: "units_sold", label: "Sold", right: true }, { key: "in_stock", label: "In stock", right: true }]} rows={d.slow_products} /></Card>
            {d.suppliers.length > 0 && <Card title="Supplier overview"><Table cols={[{ key: "name", label: "Supplier" }, { key: "orders", label: "Orders", right: true }, { key: "total", label: "Total", right: true, render: (r: Any) => money(r.total) }]} rows={d.suppliers} /></Card>}
            {d.cashiers.length > 0 && <Card title="Employee performance"><Table cols={[{ key: "name", label: "Cashier" }, { key: "transactions", label: "Bills", right: true }, { key: "revenue", label: "Revenue", right: true, render: (r: Any) => money(r.revenue) }]} rows={d.cashiers} /></Card>}
            <Card title="Recent transactions" action={<Link href="/sales" className="text-xs text-brand-600">View all</Link>} className="lg:col-span-2">
              <Table cols={[{ key: "invoice_no", label: "Invoice" }, { key: "branch", label: "Branch" }, { key: "sold_at", label: "When", render: (r: Any) => dt(r.sold_at) }, { key: "grand_total", label: "Total", right: true, render: (r: Any) => money(r.grand_total) }, { key: "payment_status", label: "Payment", render: (r: Any) => <Badge>{r.payment_status}</Badge> }]} rows={d.recent} />
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

function CashierHome() {
  const { can } = useAuth();
  const { data } = useLoad(() => api<Any>("/sales", { params: { rng: "today", page_size: 10 } }), []);
  const total = (data?.items || []).reduce((a: number, s: Any) => a + Number(s.grand_total), 0);
  return (
    <>
      <PageHead title="Today" sub="Your billing summary" action={can("sales:create") ? <Link href="/pos"><Button size="lg">Open POS</Button></Link> : undefined} />
      <div className="mb-4 grid gap-3 sm:grid-cols-2"><Stat label="Transactions today" value={data?.total ?? "-"} /><Stat label="Sales today (latest 10 shown)" value={money(total)} /></div>
      <Card title="Recent receipts"><Table cols={[{ key: "invoice_no", label: "Invoice" }, { key: "sold_at", label: "When", render: (r: Any) => dt(r.sold_at) }, { key: "customer", label: "Customer" }, { key: "grand_total", label: "Total", right: true, render: (r: Any) => money(r.grand_total) }]} rows={data?.items || []} /></Card>
    </>
  );
}
