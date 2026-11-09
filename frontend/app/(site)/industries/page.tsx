import { Grid, Hero, Section } from "@/components/Site";

export const metadata = { title: "Industries - NexaRetail ERP" };
export default function Page() {
  return (<><Hero title="Built for retail and distribution" /><Section><Grid items={[
    { title: "Clothing & apparel", text: "Categories, brands, HSN codes and fast-moving seasonal stock." },
    { title: "Supermarkets & grocery", text: "Barcode-first billing and low-stock alerts." },
    { title: "Wholesalers & distributors", text: "Supplier purchasing, credit customers and outstanding balances." },
    { title: "Electronics & accessories", text: "SKU-level tracking, returns and damaged-goods handling." },
    { title: "Pharmacy-style retail", text: "Batch and expiry tracking is not included yet; see known limitations in the README." },
    { title: "Multi-outlet franchises", text: "Central owner view with branch-restricted staff." }]} /></Section></>);
}
