import { Grid, Hero, Section } from "@/components/Site";

export const metadata = { title: "How it works - NexaRetail ERP" };
export default function Page() {
  return (<><Hero title="From sign-up to first bill in minutes" /><Section><Grid cols={2} items={[
    { title: "1. Register your business", text: "Create your workspace; you become the business owner." },
    { title: "2. Create branches", text: "Add each store with its own code, hours and manager." },
    { title: "3. Add products and suppliers", text: "Enter them manually or import a CSV. Assign SKU and barcode." },
    { title: "4. Manage inventory", text: "Record opening stock, receive purchases, transfer between branches, adjust after counts." },
    { title: "5. Start billing", text: "Cashiers scan, bill, take payment and print receipts. Stock updates in the same transaction." },
    { title: "6. Monitor performance", text: "Dashboards, reorder suggestions and Excel reports show what to do next." }]} /></Section></>);
}
