import { Hero, Section } from "@/components/Site";

export const metadata = { title: "About - NexaRetail ERP" };
export default function Page() {
  return (<><Hero title="About NexaRetail ERP" sub="A portfolio-grade, free-tier-friendly retail ERP." /><Section><div className="max-w-2xl space-y-4 text-slate-700">
    <p>NexaRetail ERP brings POS, inventory, purchasing, transfers and analytics into one application, designed to run on modest hardware with free and open-source tools.</p>
    <p>It is built with Next.js, FastAPI, SQLAlchemy and SQLite or PostgreSQL. Insights are computed with transparent, CPU-friendly rules rather than heavy AI models.</p>
    <p>The UrbanStyle Retail workspace contains fully synthetic demo data.</p></div></Section></>);
}
