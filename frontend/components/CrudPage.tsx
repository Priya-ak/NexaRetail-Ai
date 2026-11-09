"use client";
import { useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { Plus, Search } from "lucide-react";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Card, Field, Input, Modal, PageHead, Pager, Select, Table, useLoad, useToast, type Col } from "./ui";

export type FieldDef = {
  name: string; label: string; type?: "text" | "number" | "email" | "date" | "select" | "textarea" | "checkbox" | "password";
  options?: { value: string | number; label: string }[]; required?: boolean; step?: string; hint?: string;
};
type Row = Record<string, unknown> & { id: number };

/** Generic list + create/edit/deactivate screen backed by a REST collection. */
export function CrudPage({ title, sub, endpoint, cols, fields, writePerm, readPerm, searchable = true, deleteLabel = "Deactivate", defaults = {}, extraActions, listParams = {}, transform }: {
  title: string; sub?: string; endpoint: string; cols: Col<Row>[]; fields: FieldDef[]; writePerm: string; readPerm?: string; searchable?: boolean;
  deleteLabel?: string; defaults?: Record<string, unknown>; extraActions?: ReactNode; listParams?: Record<string, unknown>;
  transform?: (v: Record<string, unknown>) => Record<string, unknown>;
}) {
  const { can } = useAuth();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<Row | null | "new">(null);
  const size = 15;
  const { data, loading, error, reload } = useLoad(async () => {
    const r = await api<{ items: Row[]; total: number } | Row[]>(endpoint, { params: { q: q || undefined, page, page_size: size, ...listParams } });
    return Array.isArray(r) ? { items: r, total: r.length } : r;
  }, [endpoint, q, page, JSON.stringify(listParams)]);
  const canWrite = can(writePerm);
  const form = useForm<Record<string, unknown>>();

  const open = (row: Row | "new") => {
    const base: Record<string, unknown> = {};
    fields.forEach((f) => { base[f.name] = row === "new" ? (defaults[f.name] ?? (f.type === "checkbox" ? false : "")) : (row[f.name] ?? ""); });
    form.reset(base);
    setEdit(row);
  };
  const submit = form.handleSubmit(async (v) => {
    const body: Record<string, unknown> = {};
    fields.forEach((f) => {
      let x = v[f.name];
      if (f.type === "number") x = x === "" || x == null ? undefined : Number(x);
      else if (f.type === "select" && f.options?.some((o) => typeof o.value === "number")) x = x === "" ? null : Number(x);
      else if (x === "") x = f.required ? "" : null;
      if (x !== undefined) body[f.name] = x;
    });
    try {
      if (edit === "new") await api(endpoint, { body: transform ? transform(body) : body });
      else if (edit) await api(`${endpoint}/${edit.id}`, { method: "PUT", body: transform ? transform(body) : body });
      toast("Saved");
      setEdit(null);
      reload();
    } catch (e) { toast(errMsg(e), "err"); }
  });
  const remove = async (r: Row) => {
    if (!confirm(`${deleteLabel} this record?`)) return;
    try { await api(`${endpoint}/${r.id}`, { method: "DELETE" }); toast("Done"); reload(); } catch (e) { toast(errMsg(e), "err"); }
  };
  const allCols: Col<Row>[] = [...cols];
  if (canWrite) allCols.push({ key: "_a", label: "", right: true, render: (r) => (
    <span className="flex justify-end gap-1"><Button size="sm" variant="outline" onClick={(e) => { e.stopPropagation(); open(r); }}>Edit</Button><Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); remove(r); }}>{deleteLabel}</Button></span>
  ) });
  void readPerm;
  return (
    <>
      <PageHead title={title} sub={sub} action={<>{extraActions}{canWrite && <Button onClick={() => open("new")}><Plus size={16} /> New</Button>}</>} />
      <Card>
        {searchable && (
          <div className="relative mb-3 max-w-sm"><Search size={14} className="absolute left-3 top-3 text-slate-400" /><Input className="pl-8" placeholder="Search..." value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} /></div>
        )}
        {error ? <p className="text-sm text-red-600">{error}</p> : <Table cols={allCols} rows={data?.items || []} loading={loading} />}
        {data && <Pager page={page} total={data.total} size={size} onPage={setPage} />}
      </Card>
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit === "new" ? `New ${title}` : `Edit ${title}`}>
        <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2">
          {fields.map((f) => (
            <div key={f.name} className={f.type === "textarea" ? "sm:col-span-2" : ""}>
              <Field label={f.label + (f.required ? " *" : "")} error={form.formState.errors[f.name]?.message as string | undefined}>
                {f.type === "select" ? (
                  <Select {...form.register(f.name, { required: f.required && "Required" })}>{!f.required && <option value="">-</option>}{f.options?.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</Select>
                ) : f.type === "textarea" ? (
                  <textarea className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800" rows={2} {...form.register(f.name)} />
                ) : f.type === "checkbox" ? (
                  <input type="checkbox" {...form.register(f.name)} />
                ) : (
                  <Input type={f.type || "text"} step={f.step || (f.type === "number" ? "any" : undefined)} {...form.register(f.name, { required: f.required && "Required" })} />
                )}
              </Field>
              {f.hint && <p className="mt-0.5 text-xs text-slate-500">{f.hint}</p>}
            </div>
          ))}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button type="submit" disabled={form.formState.isSubmitting}>Save</Button></div>
        </form>
      </Modal>
    </>
  );
}
export const status = (r: Row) => <Badge>{String(r.status)}</Badge>;
