"use client";
import { useState } from "react";
import { api, errMsg } from "@/lib/api";
import { Button, Field, Input } from "@/components/ui";

export default function Page() {
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [pw, setPw] = useState("");
  const [msg, setMsg] = useState("");
  const [demo, setDemo] = useState("");
  const send = async () => {
    try { const r = await api<{ message: string; demo_reset_token?: string }>("/auth/forgot-password", { body: { email } }); setMsg(r.message); if (r.demo_reset_token) { setDemo(r.demo_reset_token); setToken(r.demo_reset_token); } } catch (e) { setMsg(errMsg(e)); }
  };
  const reset = async () => { try { await api("/auth/reset-password", { body: { token, new_password: pw } }); setMsg("Password updated. You can log in now."); } catch (e) { setMsg(errMsg(e)); } };
  return (
    <div className="mx-auto max-w-md space-y-4 px-4 py-14"><h1 className="text-2xl font-semibold">Reset password</h1>
      <p className="text-sm text-slate-600">No email provider is bundled. In demo mode the reset token is shown below so the flow can be tested.</p>
      <Field label="Email"><Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field><Button onClick={send} disabled={!email}>Request reset</Button>
      {demo && <p className="break-all rounded bg-amber-50 p-2 text-xs">Demo token: {demo}</p>}
      {token && <><Field label="Token"><Input value={token} onChange={(e) => setToken(e.target.value)} /></Field><Field label="New password (min 8)"><Input type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field><Button onClick={reset} disabled={pw.length < 8}>Set new password</Button></>}
      {msg && <p role="status" className="text-sm">{msg}</p>}</div>
  );
}
