"use client";
import { CrudPage, status } from "@/components/CrudPage";

const st = { name: "status", label: "Status", type: "select" as const, required: true, options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] };
export default function Page() {
  return (
    <CrudPage title="Customers" sub="Walk-in billing needs no customer record" endpoint="/customers" writePerm="customers:write"
      cols={[{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "phone", label: "Phone" }, { key: "customer_type", label: "Type" },
        { key: "loyalty_points", label: "Points", right: true }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "phone", label: "Phone" }, { name: "email", label: "Email", type: "email" }, { name: "gstin", label: "GSTIN" },
        { name: "customer_type", label: "Type", type: "select", required: true, options: [{ value: "retail", label: "Retail" }, { value: "wholesale", label: "Wholesale" }] },
        { name: "address", label: "Address", type: "textarea" }, st]}
      defaults={{ status: "active", customer_type: "retail" }} />
  );
}
