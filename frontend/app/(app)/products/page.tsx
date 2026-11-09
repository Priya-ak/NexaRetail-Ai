"use client";
import { useRef } from "react";
import { Download, Upload } from "lucide-react";
import { CrudPage, status } from "@/components/CrudPage";
import { Button, useLoad, useToast } from "@/components/ui";
import { API, api, download, errMsg, getToken, money } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function Page() {
  const { can } = useAuth();
  const toast = useToast();
  const file = useRef<HTMLInputElement>(null);
  const cats = useLoad(() => api<{ id: number; name: string }[]>("/categories"), []);
  const sups = useLoad(() => (can("suppliers:read") ? api<{ items: { id: number; name: string }[] }>("/suppliers", { params: { page_size: 200 } }) : Promise.resolve({ items: [] })), []);
  const importCsv = async (f: File) => {
    const fd = new FormData();
    fd.append("file", f);
    try {
      const res = await fetch(`${API}/products/import`, { method: "POST", body: fd, headers: { Authorization: `Bearer ${getToken()}` } });
      const j = await res.json();
      if (!res.ok) throw new Error(j.detail);
      toast(`Imported ${j.created} products, ${j.errors.length} rows skipped`);
    } catch (e) { toast(errMsg(e), "err"); }
  };
  return (
    <CrudPage title="Products" sub="SKU and barcode must be unique within your business" endpoint="/products" writePerm="products:write" deleteLabel="Archive"
      extraActions={<>
        <Button variant="outline" onClick={() => download("/products/export", {}, "products.csv").catch((e) => toast(errMsg(e), "err"))}><Download size={15} /> CSV</Button>
        {can("products:write") && <><input ref={file} type="file" accept=".csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} /><Button variant="outline" onClick={() => file.current?.click()}><Upload size={15} /> Import</Button></>}
      </>}
      cols={[{ key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "barcode", label: "Barcode" },
        { key: "selling_price", label: "Price", right: true, render: (r) => money(r.selling_price) }, { key: "cost_price", label: "Cost", right: true, render: (r) => money(r.cost_price) },
        { key: "tax_rate", label: "Tax %", right: true }, { key: "available", label: "Stock", right: true }, { key: "status", label: "Status", render: status }]}
      fields={[{ name: "name", label: "Name", required: true }, { name: "sku", label: "SKU", required: true }, { name: "barcode", label: "Barcode" }, { name: "brand", label: "Brand" },
        { name: "category_id", label: "Category", type: "select", options: (cats.data || []).map((c) => ({ value: c.id, label: c.name })) },
        { name: "supplier_id", label: "Supplier", type: "select", options: (sups.data?.items || []).map((c) => ({ value: c.id, label: c.name })) },
        { name: "selling_price", label: "Selling price", type: "number", required: true }, { name: "cost_price", label: "Cost price", type: "number" },
        { name: "tax_rate", label: "Tax rate %", type: "number" }, { name: "hsn_code", label: "HSN code" }, { name: "unit", label: "Unit" },
        { name: "min_stock", label: "Minimum stock", type: "number" }, { name: "reorder_qty", label: "Reorder quantity", type: "number" },
        { name: "description", label: "Description", type: "textarea" },
        { name: "status", label: "Status", type: "select", required: true, options: [{ value: "active", label: "Active" }, { value: "archived", label: "Archived" }] }]}
      defaults={{ status: "active", unit: "pcs", tax_rate: 5, min_stock: 5, reorder_qty: 20, cost_price: 0 }} />
  );
}
