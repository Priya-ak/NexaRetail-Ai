"use client";
import { CrudPage, status } from "@/components/CrudPage";

export default function Page() {
  return (
    <CrudPage title="Categories" sub="Group products for reporting and POS filters" endpoint="/categories" writePerm="products:write" deleteLabel="Delete"
      cols={[{ key: "name", label: "Name" }, { key: "description", label: "Description" }, { key: "product_count", label: "Active products", right: true }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "description", label: "Description", type: "textarea" },
        { name: "status", label: "Status", type: "select", required: true, options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] }]}
      defaults={{ status: "active" }} searchable={false} />
  );
}
