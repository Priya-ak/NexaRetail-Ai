"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, getToken, setToken } from "./api";

export type Me = {
  id: number; name: string; email: string; is_super_admin: boolean; role: string | null; branch_id: number | null;
  permissions: string[]; business: { id: number; name: string; currency: string; is_demo: boolean } | null;
};
export type Branch = { id: number; name: string; code: string; status: string };

type AuthCtx = {
  me: Me | null; loading: boolean; branches: Branch[]; branchId: number | null; setBranchId: (id: number | null) => void;
  can: (p: string) => boolean; googleLogin: (credential: string, businessName?: string) => Promise<void>; login: (email: string, password: string) => Promise<void>; logout: () => Promise<void>; reload: () => Promise<void>;
};
const C = createContext<AuthCtx>(null as unknown as AuthCtx);
export const useAuth = () => useContext(C);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [branchId, setBranchState] = useState<number | null>(null);

  const reload = useCallback(async () => {
    if (!getToken()) { setMe(null); setLoading(false); return; }
    try {
      const u = await api<Me>("/auth/me");
      setMe(u);
      if (u.permissions.includes("branches:read")) {
        const b = await api<Branch[]>("/branches");
        setBranches(b.filter((x) => x.status === "active"));
      }
      if (u.branch_id) setBranchState(u.branch_id);
      else {
        const s = window.localStorage.getItem("nexa_branch");
        setBranchState(s ? Number(s) : null);
      }
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { reload(); }, [reload]);

  const setBranchId = (id: number | null) => {
    setBranchState(id);
    if (id) window.localStorage.setItem("nexa_branch", String(id));
    else window.localStorage.removeItem("nexa_branch");
  };
  const login = async (email: string, password: string) => {
    const r = await api<{ access_token: string }>("/auth/login", { body: { email, password } });
    setToken(r.access_token);
    await reload();
  };
  const googleLogin = async (credential: string, businessName?: string) => {
    const r = await api<{ access_token: string }>("/auth/google", { body: { credential, business_name: businessName || undefined } });
    setToken(r.access_token);
    await reload();
  };
  const logout = async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ }
    setToken(null);
    setMe(null);
    window.location.href = "/login";
  };
  const can = (p: string) => !!me?.permissions.includes(p);
  return <C.Provider value={{ me, loading, branches, branchId, setBranchId, can, googleLogin, login, logout, reload }}>{children}</C.Provider>;
}
