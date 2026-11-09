"use client";
import { useState } from "react";
import { api, dt } from "@/lib/api";
import { Card, Input, PageHead, Pager, Table, useLoad } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Audit() {
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const { data, loading } = useLoad(() => api<Any>("/audit-logs", { params: { action: action || undefined, page, page_size: 25 } }), [action, page]);
  return (
    <>
      <PageHead title="Audit log" sub="Who did what, and when" />
      <Card>
        <Input className="mb-3 !w-64" placeholder="Filter by action prefix, e.g. sale, stock, po" value={action} onChange={(e) => { setAction(e.target.value); setPage(1); }} />
        <Table loading={loading} rows={data?.items || []} cols={[{ key: "created_at", label: "When", render: (r: Any) => dt(r.created_at) }, { key: "user", label: "User" }, { key: "action", label: "Action" }, { key: "entity", label: "Entity" }, { key: "detail", label: "Detail", render: (r: Any) => <span className="text-xs text-slate-500">{r.detail ? JSON.stringify(r.detail) : ""}</span> }]} />
        {data && <Pager page={page} total={data.total} size={25} onPage={setPage} />}
      </Card>
    </>
  );
}
