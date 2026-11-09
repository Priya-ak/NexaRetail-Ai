import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "./Logo";

const LINKS = [["/features", "Features"], ["/how-it-works", "How it works"], ["/industries", "Industries"], ["/pricing", "Pricing"], ["/about", "About"], ["/faq", "FAQ"], ["/contact", "Contact"]];

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4">
        <Link href="/"><Logo /></Link>
        <nav className="hidden flex-1 gap-5 text-sm text-slate-600 md:flex" aria-label="Site">{LINKS.map(([h, l]) => <Link key={h} href={h} className="hover:text-brand-600">{l}</Link>)}</nav>
        <div className="ml-auto flex items-center gap-2 text-sm">
          <Link href="/login" className="rounded-md px-3 py-2 hover:bg-slate-100">Log in</Link>
          <Link href="/register" className="rounded-md bg-brand-600 px-3.5 py-2 font-medium text-white hover:bg-brand-700">Get started</Link>
        </div>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-24 border-t border-slate-200 bg-white">
      <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 text-sm text-slate-600 sm:grid-cols-3">
        <div><Logo /><p className="mt-3 max-w-xs">One platform to manage your entire retail business.</p></div>
        <div className="grid grid-cols-2 gap-2">{LINKS.map(([h, l]) => <Link key={h} href={h} className="hover:text-brand-600">{l}</Link>)}</div>
        <p className="text-xs text-slate-500">Demo workspace data is synthetic. Pricing shown is illustrative only. NexaRetail does not process card or UPI payments and does not claim statutory GST compliance.</p>
      </div>
    </footer>
  );
}

export function SiteShell({ children }: { children: ReactNode }) {
  return <div className="min-h-screen bg-white text-slate-900"><SiteHeader />{children}<SiteFooter /></div>;
}

export const Hero = ({ title, sub, children }: { title: string; sub?: string; children?: ReactNode }) => (
  <section className="bg-gradient-to-b from-brand-50 to-white"><div className="mx-auto max-w-6xl px-4 py-16 sm:py-20"><h1 className="max-w-3xl text-4xl font-bold tracking-tight text-brand-900 sm:text-5xl">{title}</h1>{sub && <p className="mt-4 max-w-2xl text-lg text-slate-600">{sub}</p>}{children}</div></section>
);
export const Section = ({ title, sub, children }: { title?: string; sub?: string; children: ReactNode }) => (
  <section className="mx-auto max-w-6xl px-4 py-12">{title && <h2 className="text-2xl font-semibold text-brand-900">{title}</h2>}{sub && <p className="mt-2 max-w-2xl text-slate-600">{sub}</p>}<div className="mt-6">{children}</div></section>
);
export const Grid = ({ items, cols = 3 }: { items: { title: string; text: string }[]; cols?: number }) => (
  <div className={`grid gap-4 sm:grid-cols-2 ${cols === 3 ? "lg:grid-cols-3" : cols === 2 ? "" : "lg:grid-cols-4"}`}>{items.map((i) => <div key={i.title} className="rounded-lg border border-slate-200 p-5"><h3 className="font-semibold">{i.title}</h3><p className="mt-1.5 text-sm text-slate-600">{i.text}</p></div>)}</div>
);

export const FEATURES = [
  { title: "POS billing", text: "Fast cashier screen with barcode (keyboard scanner or camera), split payments, discounts within limits, and 80mm / A4 receipts." },
  { title: "Inventory ledger", text: "Branch-wise stock built on an append-only movement ledger. Every adjustment is traceable and balances can be reconciled." },
  { title: "Multi-branch management", text: "Manage branches centrally, compare performance, and keep each branch's staff inside their own branch." },
  { title: "Purchase management", text: "Purchase orders with approval, partial goods receipts, damaged-item handling and supplier payments." },
  { title: "Stock transfers", text: "Request, approve, dispatch and receive stock between branches with in-transit tracking." },
  { title: "Customers & suppliers", text: "Purchase history, outstanding balances, GSTIN fields and walk-in billing." },
  { title: "Sales analytics", text: "Database-backed dashboards: revenue, profit estimate, top products, branch comparison and trends." },
  { title: "AI-assisted insights", text: "Transparent, rule-based insights and reorder suggestions that show their formula. Runs on a 4 GB laptop; no cloud AI." },
  { title: "Reports & exports", text: "19 report types with date, branch and category filters, exported to formatted Excel." },
];
