"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, dt, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, PageHead, Stat, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Admin() {
  const { me } = useAuth();
  const toast = useToast();
  const ov = useLoad(() => api<Any>("/admin/overview"), []);
  const biz = useLoad(() => api<Any[]>("/admin/businesses"), []);
  if (!me?.is_super_admin) return <p className="text-sm">Platform administrators only.</p>;
  const toggle = async (b: Any) => {
    try { await api(`/admin/businesses/${b.id}/status`, { method: "PUT", body: { status: b.status === "active" ? "inactive" : "active" } }); biz.reload(); ov.reload(); }
    catch (e) { toast(errMsg(e), "err"); }
  };
  const o = ov.data;
  return (
    <>
      <PageHead title="Platform admin" sub="Platform-level metrics only. Tenant financial data is not exposed here." />
      {o && <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Businesses" value={o.businesses} hint={`${o.active_businesses} active`} /><Stat label="Branches" value={o.branches} />
        <Stat label="Users" value={o.users} hint={`${o.active_users} active`} /><Stat label="Transactions (30d)" value={o.transactions_30d} hint={`System: ${o.system.status}, DB ${o.system.database}`} /></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Registrations (30 days)"><div className="h-56"><ResponsiveContainer><BarChart data={o?.registrations_30d || []}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="date" tickFormatter={(v) => String(v).slice(5)} /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="count" fill="#2b59c3" /></BarChart></ResponsiveContainer></div></Card>
        <Card title="Business accounts" className="lg:col-span-2"><Table rows={biz.data || []} cols={[{ key: "name", label: "Business" }, { key: "business_type", label: "Type" }, { key: "branches", label: "Branches", right: true }, { key: "users", label: "Users", right: true },
          { key: "created_at", label: "Created", render: (r: Any) => dt(r.created_at) }, { key: "status", label: "Status", render: (r: Any) => <Badge>{r.status}</Badge> },
          { key: "a", label: "", right: true, render: (r: Any) => <Button size="sm" variant="outline" onClick={() => toggle(r)}>{r.status === "active" ? "Deactivate" : "Activate"}</Button> }]} /></Card>
      </div>
    </>
  );
}
