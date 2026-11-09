"use client";
import { useState } from "react";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, CartesianGrid } from "recharts";
import { api, errMsg, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, PageHead, Table, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const tone: Record<string, string> = { positive: "green", warning: "amber", info: "blue" };

export default function Insights() {
  const { me, branchId, can } = useAuth();
  const toast = useToast();
  const branch = me?.branch_id ?? branchId ?? undefined;
  const [ans, setAns] = useState<Any | null>(null);
  const ins = useLoad(() => api<Any>("/ai/insights", { params: { branch_id: branch } }), [branch]);
  const fc = useLoad(() => api<Any>("/ai/sales-trends", { params: { branch_id: branch } }), [branch]);
  const re = useLoad(() => (can("inventory:read") ? api<Any>("/ai/reorder-suggestions", { params: { branch_id: branch } }) : Promise.resolve(null)), [branch]);
  const qs = useLoad(() => api<Any[]>("/ai/questions"), []);
  const ask = async (id: string) => { try { setAns(await api(`/ai/ask`, { params: { question_id: id } })); } catch (e) { toast(errMsg(e), "err"); } };
  return (
    <>
      <PageHead title="AI-assisted insights" sub="Rule-based analytics on your real sales and stock data. No external AI service, no GPU." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Business insights">
          {ins.loading ? <p className="text-sm text-slate-500">Analysing...</p> : ins.data?.status === "insufficient_data" ? <p className="text-sm text-slate-600">{ins.data.message}</p> : (
            <ul className="space-y-3">{ins.data?.insights.map((i: Any, k: number) => (
              <li key={k} className="rounded-md border border-slate-200 p-3 text-sm dark:border-slate-700"><div className="flex items-center gap-2"><Badge tone={tone[i.severity]}>{i.severity}</Badge><b>{i.title}</b></div><p className="mt-1">{i.detail}</p><p className="mt-1 text-xs text-slate-500">Basis: {i.basis}</p></li>))}
              {!ins.data?.insights.length && <p className="text-sm text-slate-500">No notable patterns found in this period.</p>}</ul>)}
        </Card>
        <Card title="Ask a question (predefined, safe queries)">
          <div className="flex flex-wrap gap-2">{qs.data?.map((q) => <Button key={q.id} size="sm" variant="outline" onClick={() => ask(q.id)}>{q.question}</Button>)}</div>
          {ans && <div className="mt-4 rounded-md bg-slate-100 p-3 text-sm dark:bg-slate-800"><b>{ans.question}</b><p className="mt-1">{ans.answer}</p><p className="mt-1 text-xs text-slate-500">Period: {ans.basis}</p></div>}
          <p className="mt-4 text-xs text-slate-500">Each question maps to a fixed backend function that respects your role and branch permissions. Free-form SQL is never executed.</p>
        </Card>
        <Card title="7-day sales forecast" className="lg:col-span-2">
          {fc.data?.status === "ok" ? <>
            <div className="h-56"><ResponsiveContainer><LineChart data={fc.data.dates.map((d: string, i: number) => ({ date: d.slice(5), forecast: fc.data.forecast[i] }))}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="date" /><YAxis /><Tooltip formatter={(v) => money(v)} /><Line dataKey="forecast" stroke="#2b59c3" strokeWidth={2} /></LineChart></ResponsiveContainer></div>
            <p className="text-xs text-slate-500">Model: {fc.data.model.replace("_", " ")}. Back-test MAE - baseline {fc.data.backtest.baseline_mae}, linear {fc.data.backtest.linear_mae}. {fc.data.note}</p></> : <p className="text-sm text-slate-600">{fc.data?.message ?? "Loading..."}</p>}
        </Card>
        {re.data && <Card title="Reorder suggestions" className="lg:col-span-2" action={<span className="text-xs text-slate-500">{re.data.note}</span>}>
          <Table rows={re.data.items} empty="Nothing needs reordering right now." cols={[
            { key: "name", label: "Product" }, { key: "branch", label: "Branch" }, { key: "stock", label: "Stock", right: true }, { key: "incoming", label: "Incoming", right: true },
            { key: "avg_daily_demand", label: "Avg/day", right: true }, { key: "reorder_point", label: "ROP", right: true }, { key: "suggested_qty", label: "Suggest", right: true, render: (r: Any) => <b>{r.suggested_qty}</b> },
            { key: "risk", label: "Risk", render: (r: Any) => <Badge tone={r.risk === "high" ? "red" : "amber"}>{r.risk}</Badge> },
            { key: "explanation", label: "How calculated", render: (r: Any) => <span className="text-xs text-slate-500">{r.explanation}</span> }]} />
        </Card>}
      </div>
    </>
  );
}
