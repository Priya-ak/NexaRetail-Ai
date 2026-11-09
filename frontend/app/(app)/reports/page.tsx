"use client";
import { useState } from "react";
import { Download } from "lucide-react";
import { api, download, errMsg, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Card, Input, PageHead, Select, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Reports() {
  const { branches, me, branchId } = useAuth();
  const toast = useToast();
  const [name, setName] = useState("sales");
  const today = new Date().toISOString().slice(0, 10);
  const [start, setStart] = useState(new Date(Date.now() - 29 * 864e5).toISOString().slice(0, 10));
  const [end, setEnd] = useState(today);
  const [branch, setBranch] = useState<string>(me?.branch_id ? String(me.branch_id) : branchId ? String(branchId) : "");
  const cat = useLoad(() => api<Any[]>("/reports"), []);
  const params = { start, end, branch_id: branch || undefined };
  const rep = useLoad(() => api<Any>(`/reports/${name}`, { params }), [name, start, end, branch]);
  const r = rep.data;
  return (
    <>
      <PageHead title="Reports" sub="Filtered, permission-checked, exportable to Excel" action={<Button onClick={() => download("/reports/export", { name, ...params }, `${name}_${today}.xlsx`).catch((e) => toast(errMsg(e), "err"))}><Download size={15} /> Export Excel</Button>} />
      <Card className="mb-4">
        <div className="grid gap-2 sm:grid-cols-4">
          <Select value={name} onChange={(e) => setName(e.target.value)}>{cat.data?.map((c) => <option key={c.name} value={c.name}>{c.title}</option>)}</Select>
          <Input type="date" value={start} onChange={(e) => setStart(e.target.value)} /><Input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
          <Select value={branch} disabled={!!me?.branch_id} onChange={(e) => setBranch(e.target.value)}><option value="">All branches</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</Select>
        </div>
      </Card>
      <Card title={r?.title}>
        {rep.error ? <p className="text-sm text-red-600">{rep.error}</p> : (
          <>
            <Table loading={rep.loading} rows={r?.rows || []} cols={(r?.headers || []).map((h: string, i: number) => ({ key: String(i), label: h, right: r?.money_columns.includes(i), render: (row: Any[]) => (r.money_columns.includes(i) ? money(row[i]) : String(row[i] ?? "-")) }))} />
            {r?.truncated && <p className="mt-2 text-xs text-slate-500">Showing the first 1000 of {r.total_rows} rows - export to Excel for everything.</p>}
          </>)}
      </Card>
    </>
  );
}
