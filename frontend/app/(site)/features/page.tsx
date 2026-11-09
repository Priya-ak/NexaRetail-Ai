import { FEATURES, Grid, Hero, Section } from "@/components/Site";

export const metadata = { title: "Features - NexaRetail ERP" };
export default function Page() {
  return (<><Hero title="Everything a multi-branch retailer needs" sub="Built around transactional correctness: sales, payments and stock always agree." /><Section><Grid items={FEATURES} /></Section></>);
}
