import Link from "next/link";
import { Hero, Section } from "@/components/Site";

export const metadata = { title: "Pricing - NexaRetail ERP" };
const PLANS = [
  { n: "Starter", p: "999", d: "1 branch, up to 3 users", f: ["POS billing", "Inventory ledger", "Basic reports"] },
  { n: "Growth", p: "2,999", d: "Up to 5 branches, 15 users", f: ["Everything in Starter", "Purchasing and transfers", "Analytics and AI insights"], hi: true },
  { n: "Enterprise", p: "Custom", d: "Unlimited branches", f: ["Everything in Growth", "Custom integrations", "Onboarding support"] },
];
export default function Page() {
  return (<><Hero title="Simple, illustrative pricing" sub="Demo pricing for presentation only. No payments, subscriptions or billing are implemented in this project." />
    <Section><div className="grid gap-4 md:grid-cols-3">{PLANS.map((p) => (
      <div key={p.n} className={`rounded-xl border p-6 ${p.hi ? "border-brand-500 shadow-lg" : "border-slate-200"}`}>
        <h3 className="font-semibold">{p.n}</h3><p className="mt-3 text-3xl font-bold">{p.p === "Custom" ? p.p : `Rs ${p.p}`}<span className="text-sm font-normal text-slate-500">{p.p === "Custom" ? "" : " / month"}</span></p>
        <p className="mt-1 text-sm text-slate-500">{p.d}</p><ul className="mt-4 space-y-1.5 text-sm">{p.f.map((x) => <li key={x}>- {x}</li>)}</ul>
        <Link href="/register" className="mt-6 block rounded-md bg-brand-600 py-2 text-center text-sm font-medium text-white">Get started</Link></div>))}</div>
      <p className="mt-4 text-xs text-slate-500">Illustrative only - not a real offer.</p></Section></>);
}
