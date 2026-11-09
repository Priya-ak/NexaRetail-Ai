"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import {
  ArrowLeftRight, BarChart3, Bell, Building2, ClipboardList, FileBarChart, Boxes, LayoutDashboard, LogOut, Menu, Moon, Package,
  Receipt, Settings, ShieldCheck, ShoppingCart, Sparkles, Sun, Tags, Truck, Users, UserCog, Wallet, History,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { Select, cn } from "./ui";
import { Logo } from "./Logo";

const NAV: { href: string; label: string; icon: typeof Package; perm?: string; any?: string[]; superOnly?: boolean }[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/pos", label: "POS Billing", icon: ShoppingCart, perm: "sales:create" },
  { href: "/sales", label: "Sales & Returns", icon: Receipt, perm: "sales:read" },
  { href: "/products", label: "Products", icon: Package, perm: "products:read" },
  { href: "/categories", label: "Categories", icon: Tags, perm: "products:write" },
  { href: "/inventory", label: "Inventory", icon: Boxes, perm: "inventory:read" },
  { href: "/purchases", label: "Purchases", icon: ClipboardList, perm: "purchases:read" },
  { href: "/transfers", label: "Stock Transfers", icon: ArrowLeftRight, perm: "transfers:read" },
  { href: "/suppliers", label: "Suppliers", icon: Truck, perm: "suppliers:read" },
  { href: "/customers", label: "Customers", icon: Users, perm: "customers:read" },
  { href: "/expenses", label: "Expenses", icon: Wallet, perm: "expenses:read" },
  { href: "/insights", label: "AI Insights", icon: Sparkles, perm: "analytics:read" },
  { href: "/reports", label: "Reports", icon: FileBarChart, perm: "reports:read" },
  { href: "/branches", label: "Branches", icon: Building2, perm: "branches:write" },
  { href: "/employees", label: "Employees", icon: UserCog, perm: "employees:read" },
  { href: "/audit", label: "Audit Log", icon: History, perm: "audit:read" },
  { href: "/settings", label: "Settings", icon: Settings, perm: "settings:write" },
  { href: "/admin", label: "Platform Admin", icon: ShieldCheck, superOnly: true },
];

export function Shell({ children }: { children: ReactNode }) {
  const { me, loading, can, branches, branchId, setBranchId, logout } = useAuth();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [dark, setDark] = useState(false);
  const [unread, setUnread] = useState(0);

  useEffect(() => { if (!loading && !me) router.replace("/login"); }, [loading, me, router]);
  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    const d = window.localStorage.getItem("nexa_dark") === "1";
    setDark(d);
    document.documentElement.classList.toggle("dark", d);
  }, []);
  useEffect(() => {
    if (!me?.business) return;
    const load = () => api<{ unread: number }>("/notifications").then((r) => setUnread(r.unread)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, [me]);

  if (loading || !me) return <div className="grid h-screen place-items-center text-sm text-slate-500">Loading workspace...</div>;
  const toggle = () => {
    const d = !dark;
    setDark(d);
    window.localStorage.setItem("nexa_dark", d ? "1" : "0");
    document.documentElement.classList.toggle("dark", d);
  };
  const items = NAV.filter((n) => (n.superOnly ? me.is_super_admin : !n.perm || can(n.perm)) && !(!me.business && !n.superOnly));
  const crumb = items.find((n) => path.startsWith(n.href))?.label || "Workspace";

  return (
    <div className="min-h-screen lg:flex">
      <aside className={cn("no-print fixed inset-y-0 left-0 z-40 w-60 transform bg-brand-900 text-slate-200 transition lg:static lg:translate-x-0", open ? "translate-x-0" : "-translate-x-full")}>
        <div className="flex h-14 items-center px-4"><Logo light /></div>
        <nav className="space-y-0.5 overflow-y-auto px-2 pb-6" aria-label="Main">
          {items.map((n) => (
            <Link key={n.href} href={n.href} className={cn("flex items-center gap-2.5 rounded-md px-3 py-2 text-sm hover:bg-white/10", path.startsWith(n.href) && "bg-white/15 font-medium text-white")}>
              <n.icon size={16} /> {n.label}
            </Link>
          ))}
        </nav>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0 flex-1">
        <header className="no-print sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white/90 px-4 backdrop-blur dark:border-slate-700 dark:bg-slate-900/90">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu size={20} /></button>
          <nav aria-label="Breadcrumb" className="text-sm text-slate-500">{me.business?.name || "Platform"} <span className="mx-1">/</span> <span className="font-medium text-slate-900 dark:text-white">{crumb}</span></nav>
          <div className="ml-auto flex items-center gap-3">
            {me.business?.is_demo && <span className="hidden rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800 sm:inline">Demo data</span>}
            {can("branches:read") && branches.length > 0 && (
              <Select className="!w-44" value={branchId ?? ""} disabled={!!me.branch_id} onChange={(e) => setBranchId(e.target.value ? Number(e.target.value) : null)} aria-label="Branch">
                {!me.branch_id && <option value="">All branches</option>}
                {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </Select>
            )}
            <button onClick={toggle} aria-label="Toggle theme">{dark ? <Sun size={18} /> : <Moon size={18} />}</button>
            {me.business && (
              <Link href="/notifications" className="relative" aria-label="Notifications">
                <Bell size={18} />
                {unread > 0 && <span className="absolute -right-2 -top-2 rounded-full bg-red-600 px-1.5 text-[10px] font-bold text-white">{unread}</span>}
              </Link>
            )}
            <div className="hidden text-right text-xs leading-tight sm:block"><div className="font-medium">{me.name}</div><div className="text-slate-500">{me.is_super_admin ? "super admin" : me.role?.replace("_", " ")}</div></div>
            <button onClick={logout} aria-label="Log out" title="Log out"><LogOut size={18} /></button>
          </div>
        </header>
        <main className="mx-auto max-w-[1400px] p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}

export { BarChart3 };
