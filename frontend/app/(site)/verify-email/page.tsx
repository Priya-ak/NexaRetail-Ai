"use client";
import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, errMsg, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Field, Input } from "@/components/ui";

function Verify() {
  const q = useSearchParams();
  const router = useRouter();
  const { reload } = useAuth();
  const [email, setEmail] = useState(q.get("email") || "");
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [demo, setDemo] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {  // demo mode without SMTP: the register page hands the code over through sessionStorage, never the URL
    const d = window.sessionStorage.getItem("nexa_demo_code");
    if (d) { setDemo(d); window.sessionStorage.removeItem("nexa_demo_code"); }
  }, []);

  const verify = async () => {
    setErr(""); setBusy(true);
    try {
      const r = await api<{ access_token: string }>("/auth/verify-email", { body: { email, code } });
      setToken(r.access_token); await reload(); router.push("/dashboard");
    } catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
  };
  const resend = async () => {
    setErr(""); setMsg("");
    try {
      const r = await api<{ message: string; demo_verification_code?: string }>("/auth/resend-verification", { body: { email } });
      setMsg(r.message);
      if (r.demo_verification_code) setDemo(r.demo_verification_code);
    } catch (e) { setErr(errMsg(e)); }
  };
  return (
    <div className="mx-auto max-w-md space-y-4 px-4 py-14">
      <h1 className="text-2xl font-semibold">Verify your email</h1>
      <p className="text-sm text-slate-600">We sent a 6-digit code to your email address. It expires in 15 minutes.</p>
      {demo && <p role="status" className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm">Demo mode (no email server configured). Your code is <b data-testid="demo-code">{demo}</b>.</p>}
      <Field label="Email"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
      <Field label="Verification code"><Input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} /></Field>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      {msg && <p role="status" className="text-sm text-slate-600">{msg}</p>}
      <div className="flex gap-2"><Button onClick={verify} disabled={busy || code.length !== 6 || !email}>Verify</Button><Button variant="outline" onClick={resend} disabled={!email}>Resend code</Button></div>
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={null}><Verify /></Suspense>;
}
