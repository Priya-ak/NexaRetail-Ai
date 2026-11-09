"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useAuth } from "@/lib/auth";
import { errMsg } from "@/lib/api";
import { Button, Field, Input } from "@/components/ui";

const schema = z.object({ email: z.string().email("Enter a valid email"), password: z.string().min(1, "Password required") });
const DEMO = [["Owner", "owner@urbanstyle.demo"], ["Branch manager", "manager@urbanstyle.demo"], ["Cashier", "cashier@urbanstyle.demo"], ["Inventory manager", "inventory@urbanstyle.demo"], ["Accountant", "accountant@urbanstyle.demo"], ["Super admin", "admin@nexaretail.demo"]];

export default function Login() {
  const { login } = useAuth();
  const router = useRouter();
  const [err, setErr] = useState("");
  const f = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const go = f.handleSubmit(async (v) => {
    setErr("");
    try { await login(v.email, v.password); router.push("/dashboard"); } catch (e) { setErr(errMsg(e)); }
  });
  return (
    <div className="mx-auto grid max-w-4xl gap-8 px-4 py-14 md:grid-cols-2">
      <form onSubmit={go} className="space-y-4"><h1 className="text-2xl font-semibold">Log in</h1>
        <Field label="Email" error={f.formState.errors.email?.message}><Input type="email" autoComplete="username" {...f.register("email")} /></Field>
        <Field label="Password" error={f.formState.errors.password?.message}><Input type="password" autoComplete="current-password" {...f.register("password")} /></Field>
        {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
        <Button type="submit" className="w-full" disabled={f.formState.isSubmitting}>Log in</Button>
        <p className="text-sm"><Link href="/forgot-password" className="text-brand-600">Forgot password?</Link> - <Link href="/register" className="text-brand-600">Create a business</Link></p></form>
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm"><h2 className="font-semibold">Demo accounts (development only)</h2><p className="mt-1 text-slate-600">Password for all: <code>Demo@12345</code>. Run the seed script first.</p>
        <ul className="mt-3 space-y-1">{DEMO.map(([r, e]) => <li key={e}><button type="button" className="text-left hover:underline" onClick={() => { f.setValue("email", e); f.setValue("password", "Demo@12345"); }}><b>{r}</b> - {e}</button></li>)}</ul></div>
    </div>
  );
}
