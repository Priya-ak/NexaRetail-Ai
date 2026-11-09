import Link from "next/link";
import { FEATURES, Grid, Hero, Section } from "@/components/Site";

const PROBLEMS = [
  { title: "Disconnected systems", text: "Billing in one tool, stock in a spreadsheet, purchases on paper." },
  { title: "Manual stock tracking", text: "Counts drift, shortages surprise you, and overstock ties up cash." },
  { title: "Billing errors", text: "Wrong prices, tax slips and duplicate bills cost money and trust." },
  { title: "No cross-branch visibility", text: "You find out which branch is struggling weeks too late." },
  { title: "Hard supplier management", text: "Who owes what, what is pending delivery, and what to reorder." },
];
const STEPS = ["Register your business", "Create branches", "Add products and suppliers", "Manage inventory", "Start billing", "Monitor sales and performance"];

export default function Home() {
  return (
    <>
      <Hero title="Manage Your Entire Retail Business in One Place." sub="Simplify billing, inventory, purchases, suppliers and multi-branch operations with one intelligent retail management platform.">
        <div className="mt-8 flex flex-wrap gap-3">
          <Link href="/register" className="rounded-md bg-brand-600 px-5 py-3 font-medium text-white hover:bg-brand-700">Get Started</Link>
          <Link href="/features" className="rounded-md border border-slate-300 px-5 py-3 font-medium hover:bg-slate-50">Explore Features</Link>
        </div>
        <div className="mt-12 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl" aria-label="Product interface preview">
          <div className="flex items-center gap-1.5 border-b bg-slate-50 px-4 py-2"><span className="h-2.5 w-2.5 rounded-full bg-red-400" /><span className="h-2.5 w-2.5 rounded-full bg-amber-400" /><span className="h-2.5 w-2.5 rounded-full bg-emerald-400" /><span className="ml-3 text-xs text-slate-500">NexaRetail POS - Chennai Central</span></div>
          <div className="grid gap-4 p-4 text-sm sm:grid-cols-[1fr_260px]">
            <div className="grid grid-cols-3 gap-2">{["Classic Oxford Shirt", "Slim Fit Jeans", "Cotton Straight Kurti", "Polo T-Shirt", "Leather Belt", "Maxi Dress"].map((n, i) => <div key={n} className="rounded-md border p-3"><div className="font-medium">{n}</div><div className="mt-1 text-xs text-slate-500">{12 + i * 7} in stock</div></div>)}</div>
            <div className="rounded-md bg-slate-50 p-3"><div className="font-semibold">Cart</div><div className="mt-2 flex justify-between"><span>Slim Fit Jeans x2</span><span>2,998</span></div><div className="flex justify-between"><span>Tax</span><span>360</span></div><div className="mt-2 flex justify-between border-t pt-2 font-bold"><span>Total</span><span>3,358</span></div></div>
          </div>
          <p className="border-t px-4 py-2 text-xs text-slate-400">Illustrative preview with sample values.</p>
        </div>
      </Hero>
      <Section title="The problem" sub="Retail runs on dozens of small decisions. Scattered tools make each one harder."><Grid items={PROBLEMS} /></Section>
      <Section title="One platform, one source of truth" sub="NexaRetail ERP centralises sales, stock, purchasing and reporting - every stock change flows through a single ledger, so numbers agree everywhere."><Grid items={FEATURES} /></Section>
      <Section title="How it works"><ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{STEPS.map((s, i) => <li key={s} className="flex items-center gap-3 rounded-lg border p-4"><span className="grid h-8 w-8 place-items-center rounded-full bg-brand-600 text-sm font-bold text-white">{i + 1}</span>{s}</li>)}</ol></Section>
      <Section><div className="rounded-xl bg-brand-900 p-8 text-center text-white"><h2 className="text-2xl font-semibold">Try it with the UrbanStyle Retail demo</h2><p className="mt-2 text-slate-300">Three branches, 40 products and months of synthetic sales, ready to explore.</p><Link href="/login" className="mt-5 inline-block rounded-md bg-white px-5 py-3 font-medium text-brand-900">Open demo login</Link></div></Section>
    </>
  );
}
