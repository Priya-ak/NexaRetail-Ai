"use client";
import { useState } from "react";
import { Printer } from "lucide-react";
import { dt, money } from "@/lib/api";
import { Button } from "./ui";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type ReceiptData = any;

export function Receipt({ r }: { r: ReceiptData }) {
  const [mode, setMode] = useState<"thermal" | "a4">("thermal");
  const thermal = mode === "thermal";
  return (
    <div>
      <div className="no-print mb-3 flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={() => window.print()}><Printer size={14} /> Print</Button>
        <Button size="sm" variant={thermal ? "primary" : "outline"} onClick={() => setMode("thermal")}>Thermal 80mm</Button>
        <Button size="sm" variant={!thermal ? "primary" : "outline"} onClick={() => setMode("a4")}>A4 invoice</Button>
      </div>
      <div className={`print-root mx-auto bg-white p-4 text-slate-900 ${thermal ? "receipt-thermal w-[80mm] text-[11px]" : "w-full max-w-3xl text-sm"} border border-slate-200`}>
        <div className={thermal ? "text-center" : "flex items-start justify-between"}>
          <div>
            <div className="text-base font-bold">{r.business.name}</div>
            <div>{r.branch.name}{r.branch.address ? `, ${r.branch.address}` : ""}</div>
            {r.business.gstin && <div>GSTIN: {r.business.gstin}</div>}
            {r.branch.phone && <div>Tel: {r.branch.phone}</div>}
          </div>
          <div className={thermal ? "mt-2" : "text-right"}>
            <div className="font-semibold">{thermal ? "TAX INVOICE / RECEIPT" : "TAX INVOICE"}</div>
            <div>{r.invoice_no}</div>
            <div>{dt(r.sold_at)}</div>
          </div>
        </div>
        <div className="my-2 border-t border-dashed border-slate-400 pt-2">
          <div>Cashier: {r.cashier}</div>
          <div>Customer: {r.customer.name}{r.customer.phone ? ` (${r.customer.phone})` : ""}</div>
        </div>
        <table className="w-full">
          <thead><tr className="border-b border-slate-400 text-left"><th>Item</th><th className="text-right">Qty</th><th className="text-right">Rate</th><th className="text-right">Tax</th><th className="text-right">Total</th></tr></thead>
          <tbody>
            {r.items.map((i: ReceiptData, k: number) => (
              <tr key={k} className="align-top">
                <td>{i.name}{!thermal && i.hsn_code ? <span className="text-slate-500"> (HSN {i.hsn_code})</span> : null}{Number(i.discount_amount) > 0 && <div className="text-slate-500">Disc -{money(i.discount_amount)}</div>}</td>
                <td className="text-right">{i.quantity}</td><td className="text-right">{money(i.unit_price)}</td>
                <td className="text-right">{i.tax_rate}%</td><td className="text-right">{money(i.line_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="mt-2 space-y-0.5 border-t border-dashed border-slate-400 pt-2">
          <Row k="Taxable value" v={money(r.subtotal)} />
          {Number(r.discount_total) > 0 && <Row k="Discount given" v={money(r.discount_total)} />}
          <Row k={`CGST`} v={money(r.items.reduce((s: number, i: ReceiptData) => s + Number(i.cgst), 0))} />
          <Row k={`SGST`} v={money(r.items.reduce((s: number, i: ReceiptData) => s + Number(i.sgst), 0))} />
          <Row k="Grand total" v={money(r.grand_total)} bold />
          {r.payments.filter((p: ReceiptData) => p.direction === "in").map((p: ReceiptData, k: number) => <Row key={k} k={`Paid (${p.method.replace("_", " ")})`} v={money(p.amount)} />)}
          {Number(r.change_due) > 0 && <Row k="Change returned" v={money(r.change_due)} />}
          {Number(r.balance_due) > 0 && <Row k="Balance due" v={money(r.balance_due)} bold />}
          {r.returns.map((x: ReceiptData) => <Row key={x.return_no} k={`Refund ${x.return_no}`} v={`-${money(x.refund_amount)}`} />)}
        </div>
        <p className="mt-3 text-center">Thank you for shopping with {r.business.name}!</p>
      </div>
    </div>
  );
}
const Row = ({ k, v, bold }: { k: string; v: string; bold?: boolean }) => <div className={`flex justify-between ${bold ? "text-sm font-bold" : ""}`}><span>{k}</span><span>{v}</span></div>;
