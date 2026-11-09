"use client";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { api, errMsg } from "@/lib/api";
import { Button, Card, Field, Input, PageHead, useLoad, useToast } from "@/components/ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
const BIZ = ["name", "business_type", "gstin", "email", "phone", "address", "currency", "timezone"];
const NUM = ["default_tax_rate", "max_cashier_discount_pct", "safety_stock_days", "review_period_days", "default_lead_time_days"];
const BOOL = [["allow_negative_stock", "Allow negative stock"], ["prices_include_tax", "Selling prices include tax"], ["gst_enabled", "Charge GST / tax"], ["credit_sales_enabled", "Allow credit sales to known customers"]];

export default function Settings() {
  const toast = useToast();
  const biz = useLoad(() => api<Any>("/business"), []);
  const set = useLoad(() => api<Any>("/business/settings"), []);
  const fb = useForm<Any>(), fs = useForm<Any>();
  useEffect(() => { if (biz.data) fb.reset(biz.data); }, [biz.data]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (set.data) fs.reset(set.data); }, [set.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const saveBiz = fb.handleSubmit(async (v) => { try { await api("/business", { method: "PUT", body: Object.fromEntries(BIZ.map((k) => [k, v[k] === "" ? null : v[k]])) }); toast("Business saved"); } catch (e) { toast(errMsg(e), "err"); } });
  const saveSet = fs.handleSubmit(async (v) => {
    const body: Any = { invoice_prefix: v.invoice_prefix };
    NUM.forEach((k) => (body[k] = Number(v[k]))); BOOL.forEach(([k]) => (body[k] = !!v[k]));
    try { await api("/business/settings", { method: "PUT", body }); toast("Settings saved"); } catch (e) { toast(errMsg(e), "err"); }
  });
  return (
    <>
      <PageHead title="Settings" sub="Tax and discount rules are stored with each invoice, so changing them never alters past bills" />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Business profile"><form onSubmit={saveBiz} className="grid gap-3 sm:grid-cols-2">{BIZ.map((k) => <Field key={k} label={k.replace("_", " ")}><Input {...fb.register(k)} /></Field>)}<div className="sm:col-span-2"><Button type="submit">Save</Button></div></form></Card>
        <Card title="Operations & tax"><form onSubmit={saveSet} className="grid gap-3 sm:grid-cols-2">
          {BOOL.map(([k, l]) => <label key={k} className="flex items-center gap-2 text-sm sm:col-span-2"><input type="checkbox" {...fs.register(k)} /> {l}</label>)}
          {NUM.map((k) => <Field key={k} label={k.replace(/_/g, " ")}><Input type="number" step="any" {...fs.register(k)} /></Field>)}
          <Field label="invoice prefix"><Input {...fs.register("invoice_prefix")} /></Field>
          <p className="text-xs text-slate-500 sm:col-span-2">GST fields are provided for convenience; this software does not claim statutory GST compliance or e-invoicing integration.</p>
          <div className="sm:col-span-2"><Button type="submit">Save</Button></div></form></Card>
      </div>
    </>
  );
}
