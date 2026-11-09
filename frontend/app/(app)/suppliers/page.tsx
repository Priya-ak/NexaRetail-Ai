"use client";
import { CrudPage, status } from "@/components/CrudPage";

export default function Page() {
  return (
    <CrudPage title="Suppliers" sub="Lead time feeds the reorder suggestions" endpoint="/suppliers" writePerm="suppliers:write"
      cols={[{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "contact_person", label: "Contact" }, { key: "phone", label: "Phone" },
        { key: "payment_terms", label: "Terms" }, { key: "lead_time_days", label: "Lead time (d)", right: true }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "contact_person", label: "Contact person" }, { name: "phone", label: "Phone" },
        { name: "email", label: "Email", type: "email" }, { name: "gstin", label: "GSTIN" }, { name: "payment_terms", label: "Payment terms" },
        { name: "lead_time_days", label: "Lead time (days)", type: "number" }, { name: "address", label: "Address", type: "textarea" },
        { name: "status", label: "Status", type: "select", required: true, options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] }]}
      defaults={{ status: "active", lead_time_days: 7 }} />
  );
}
