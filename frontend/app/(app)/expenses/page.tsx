"use client";
import { CrudPage } from "@/components/CrudPage";
import { useAuth } from "@/lib/auth";
import { useLoad } from "@/components/ui";
import { api, money } from "@/lib/api";

export default function Page() {
  const { branches } = useAuth();
  const cats = useLoad(() => api<{ id: number; name: string }[]>("/expense-categories"), []);
  return (
    <CrudPage title="Expenses" sub="Operating expenses feed the profit estimate" endpoint="/expenses" writePerm="expenses:write" deleteLabel="Delete" searchable={false}
      cols={[{ key: "expense_date", label: "Date" }, { key: "category", label: "Category" }, { key: "description", label: "Description" },
        { key: "payment_method", label: "Method" }, { key: "amount", label: "Amount", right: true, render: (r) => money(r.amount) }]}
      fields={[{ name: "description", label: "Description", required: true }, { name: "amount", label: "Amount", type: "number", required: true },
        { name: "expense_date", label: "Date", type: "date" },
        { name: "category_id", label: "Category", type: "select", options: (cats.data || []).map((c) => ({ value: c.id, label: c.name })) },
        { name: "branch_id", label: "Branch", type: "select", options: branches.map((b) => ({ value: b.id, label: b.name })) },
        { name: "payment_method", label: "Payment method", type: "select", options: ["cash", "card", "upi", "bank_transfer"].map((v) => ({ value: v, label: v })) },
        { name: "reference", label: "Reference" }, { name: "notes", label: "Notes", type: "textarea" }]} />
  );
}
