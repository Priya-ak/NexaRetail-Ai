"use client";
import Link from "next/link";
import { api, dt } from "@/lib/api";
import { Badge, Button, Card, PageHead, useLoad } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export default function Notifications() {
  const { data, loading, reload } = useLoad(() => api<Any>("/notifications", { params: { limit: 100 } }), []);
  const read = async (id: number) => { await api(`/notifications/${id}/read`, { method: "POST" }); reload(); };
  return (
    <>
      <PageHead title="Notifications" sub={`${data?.unread ?? 0} unread`} action={<Button variant="outline" onClick={async () => { await api("/notifications/read-all", { method: "POST" }); reload(); }}>Mark all read</Button>} />
      <Card>
        {loading && <p className="text-sm text-slate-500">Loading...</p>}
        <ul className="divide-y divide-slate-100 dark:divide-slate-800">{data?.items.map((n: Any) => (
          <li key={n.id} className={`flex items-start gap-3 py-3 ${n.is_read ? "opacity-60" : ""}`}>
            <Badge tone="blue">{n.kind.replace("_", " ")}</Badge>
            <div className="flex-1 text-sm"><div className="font-medium">{n.title}</div>{n.message && <div className="text-slate-500">{n.message}</div>}<div className="text-xs text-slate-400">{dt(n.created_at)}</div></div>
            {n.link && <Link href={n.link} className="text-xs text-brand-600">Open</Link>}
            {!n.is_read && <Button size="sm" variant="ghost" onClick={() => read(n.id)}>Mark read</Button>}
          </li>))}</ul>
        {!loading && !data?.items.length && <p className="py-8 text-center text-sm text-slate-500">You are all caught up.</p>}
      </Card>
    </>
  );
}
