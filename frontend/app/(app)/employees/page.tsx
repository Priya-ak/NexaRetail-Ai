"use client";
import { CrudPage, status } from "@/components/CrudPage";
import { useAuth } from "@/lib/auth";

const roles = ["owner", "branch_manager", "cashier", "inventory_manager", "accountant", "employee"];
export default function Page() {
  const { branches } = useAuth();
  const name = (id: unknown) => branches.find((b) => b.id === id)?.name || "All branches";
  return (
    <CrudPage title="Employees" sub="Roles and branch assignment are enforced by the API" endpoint="/employees" writePerm="employees:write" searchable={false}
      cols={[{ key: "name", label: "Name" }, { key: "email", label: "Email" }, { key: "role", label: "Role", render: (r) => String(r.role).replace("_", " ") },
        { key: "branch_id", label: "Branch", render: (r) => name(r.branch_id) }, { key: "employee_code", label: "Code" }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "email", label: "Email", type: "email", required: true }, { name: "phone", label: "Phone" },
        { name: "password", label: "Password", type: "password", hint: "Required for new employees; leave blank to keep the current one" },
        { name: "role", label: "Role", type: "select", required: true, options: roles.map((r) => ({ value: r, label: r.replace("_", " ") })) },
        { name: "branch_id", label: "Branch", type: "select", hint: "Required for managers and cashiers", options: branches.map((b) => ({ value: b.id, label: b.name })) },
        { name: "employee_code", label: "Employee code" },
        { name: "status", label: "Status", type: "select", required: true, options: [{ value: "active", label: "Active" }, { value: "inactive", label: "Inactive" }] }]}
      defaults={{ status: "active", role: "cashier" }} />
  );
}
