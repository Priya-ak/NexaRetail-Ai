import { Hero, Section } from "@/components/Site";

export const metadata = { title: "FAQ - NexaRetail ERP" };
const QA = [
  ["Does it process card or UPI payments?", "No. Cashiers record the payment method and amount confirmed on their own terminal or app."],
  ["Do I need a GPU or cloud AI?", "No. Insights use lightweight rules and simple statistics on your own data."],
  ["Can my cashier see other branches?", "No. Branch-restricted roles are limited server-side to their branch."],
  ["Is it GST compliant?", "GST-ready fields (GSTIN, HSN, CGST/SGST) are included, but there is no government integration and no compliance claim."],
  ["Does it work with a barcode scanner?", "Yes. Keyboard-style scanners type into the barcode field; camera scanning works in supporting browsers."],
  ["Where is my data stored?", "In SQLite locally, or PostgreSQL (for example Supabase free tier) when configured."],
];
export default function Page() {
  return (<><Hero title="Frequently asked questions" /><Section><div className="max-w-3xl divide-y">{QA.map(([q, a]) => <details key={q} className="py-4"><summary className="cursor-pointer font-medium">{q}</summary><p className="mt-2 text-slate-600">{a}</p></details>)}</div></Section></>);
}
