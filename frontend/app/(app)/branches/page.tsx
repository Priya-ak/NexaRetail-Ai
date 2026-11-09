"use client";
import { CrudPage, status } from "@/components/CrudPage";

export default function Page() {
  return (
    <CrudPage title="Branches" sub="Each branch keeps its own stock, sales and staff" endpoint="/branches" writePerm="branches:write" searchable={false}
      cols={[{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "address", label: "Address" }, { key: "operating_hours", label: "Hours" }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "code", label: "Code", required: true }, { name: "phone", label: "Phone" },
        { name: "email", label: "Email", type: "email" }, { name: "operating_hours", label: "Operating hours" }, { name: "address", label: "Address", type: "textarea" },
        { name: "status", label: "Status", type: "select", required: true, options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] }]}
      defaults={{ status: "active" }} />
  );
}
