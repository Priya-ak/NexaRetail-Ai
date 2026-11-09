"use client";
import {
  createContext, useCallback, useContext, useEffect, useState,
  type ButtonHTMLAttributes, type ComponentProps, type ReactNode, type SelectHTMLAttributes,
} from "react";
import { X } from "lucide-react";

export const cn = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");

export function Button({ variant = "primary", size = "md", className, ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "outline" | "ghost" | "danger"; size?: "sm" | "md" | "lg" }) {
  const v = {
    primary: "bg-brand-600 text-white hover:bg-brand-700",
    outline: "border border-slate-300 dark:border-slate-600 hover:bg-slate-100 dark:hover:bg-slate-800",
    ghost: "hover:bg-slate-100 dark:hover:bg-slate-800",
    danger: "bg-red-600 text-white hover:bg-red-700",
  }[variant];
  const s = { sm: "px-2.5 py-1 text-xs", md: "px-3.5 py-2 text-sm", lg: "px-5 py-3 text-base" }[size];
  return <button {...p} className={cn("inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition disabled:pointer-events-none disabled:opacity-50", v, s, className)} />;
}

export const Card = ({ children, className, title, action }: { children: ReactNode; className?: string; title?: string; action?: ReactNode }) => (
  <section className={cn("rounded-lg border border-slate-200 bg-white shadow-sm dark:border-slate-700 dark:bg-slate-900", className)}>
    {title && (
      <header className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <h3 className="text-sm font-semibold">{title}</h3>
        {action}
      </header>
    )}
    <div className="p-4">{children}</div>
  </section>
);

const fieldCls = "w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500 dark:border-slate-600 dark:bg-slate-800";
export const Input = ({ className, ...p }: ComponentProps<"input">) => <input {...p} className={cn(fieldCls, className)} />;
export const Select = ({ className, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cn(fieldCls, className)} />;
export const Field = ({ label, error, children }: { label: string; error?: string; children: ReactNode }) => (
  <label className="block text-sm">
    <span className="mb-1 block font-medium text-slate-700 dark:text-slate-300">{label}</span>
    {children}
    {error && <span className="mt-1 block text-xs text-red-600">{error}</span>}
  </label>
);

const tones: Record<string, string> = {
  green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  red: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
  amber: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  blue: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300",
  gray: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
};
const statusTone = (s: string) =>
  ["active", "paid", "received", "approved", "completed", "ok", "healthy"].includes(s) ? "green"
    : ["low", "partial", "partially_received", "submitted", "requested", "dispatched", "partially_returned", "draft"].includes(s) ? "amber"
    : ["out", "cancelled", "rejected", "unpaid", "inactive", "archived", "returned"].includes(s) ? "red" : "gray";
export const Badge = ({ children, tone }: { children: ReactNode; tone?: string }) => (
  <span className={cn("inline-block rounded-full px-2 py-0.5 text-xs font-medium", tones[tone || statusTone(String(children))])}>{String(children).replace(/_/g, " ")}</span>
);

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4" onClick={onClose} role="dialog" aria-modal="true">
      <div className={cn("mt-10 w-full rounded-lg bg-white shadow-xl dark:bg-slate-900", wide ? "max-w-3xl" : "max-w-lg")} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <h3 className="font-semibold">{title}</h3>
          <button onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export type Col<T> = { key: string; label: string; render?: (r: T) => ReactNode; right?: boolean };
export function Table<T>({ cols, rows, empty = "Nothing here yet.", loading, onRow }: { cols: Col<T>[]; rows: T[]; empty?: string; loading?: boolean; onRow?: (r: T) => void }) {
  if (loading) return <div className="space-y-2">{[0, 1, 2, 3].map((i) => <div key={i} className="h-9 animate-pulse rounded bg-slate-100 dark:bg-slate-800" />)}</div>;
  if (!rows.length) return <p className="py-10 text-center text-sm text-slate-500">{empty}</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500 dark:border-slate-700">
            {cols.map((c) => <th key={c.key} className={cn("px-3 py-2 font-medium", c.right && "text-right")}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} onClick={() => onRow?.(r)} className={cn("border-b border-slate-100 dark:border-slate-800", onRow && "cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50")}>
              {cols.map((c) => (
                <td key={c.key} className={cn("px-3 py-2", c.right && "text-right tabular-nums")}>
                  {c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "-")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
      <span>{total} records</span>
      <div className="flex items-center gap-2">
        <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onPage(page - 1)}>Prev</Button>
        <span>Page {page} / {pages}</span>
        <Button size="sm" variant="outline" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</Button>
      </div>
    </div>
  );
}

export const Stat = ({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: string; tone?: string }) => (
  <div className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
    <p className={cn("mt-1 text-2xl font-semibold tabular-nums", tone)}>{value}</p>
    {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
  </div>
);

export const PageHead = ({ title, sub, action }: { title: string; sub?: string; action?: ReactNode }) => (
  <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-xl font-semibold">{title}</h1>{sub && <p className="text-sm text-slate-500">{sub}</p>}</div>
    <div className="flex flex-wrap gap-2">{action}</div>
  </div>
);

type ToastItem = { id: number; msg: string; kind: "ok" | "err" };
const T = createContext<(msg: string, kind?: "ok" | "err") => void>(() => {});
export const useToast = () => useContext(T);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [list, setList] = useState<ToastItem[]>([]);
  const push = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setList((l) => [...l, { id, msg, kind }]);
    setTimeout(() => setList((l) => l.filter((x) => x.id !== id)), 4500);
  }, []);
  return (
    <T.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] space-y-2" aria-live="polite">
        {list.map((t) => <div key={t.id} className={cn("max-w-sm rounded-md px-4 py-2 text-sm text-white shadow-lg", t.kind === "ok" ? "bg-emerald-600" : "bg-red-600")}>{t.msg}</div>)}
      </div>
    </T.Provider>
  );
}

export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(fn, deps);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    run()
      .then((d) => { if (alive) { setData(d); setError(null); } })
      .catch((e) => { if (alive) setError(e.message); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [run, tick]);
  return { data, loading, error, reload: () => setTick((t) => t + 1) };
}
