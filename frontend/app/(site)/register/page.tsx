"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { api, errMsg, setToken } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Button, Field, Input } from "@/components/ui";

const schema = z.object({
  business_name: z.string().min(2, "At least 2 characters"), owner_name: z.string().min(2, "At least 2 characters"),
  email: z.string().email("Enter a valid email"), password: z.string().min(8, "At least 8 characters"), phone: z.string().optional(), gstin: z.string().optional(),
});

export default function Register() {
  const router = useRouter();
  const { reload } = useAuth();
  const [err, setErr] = useState("");
  const f = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const go = f.handleSubmit(async (v) => {
    setErr("");
    try {
      const body = Object.fromEntries(Object.entries(v).filter(([, x]) => x !== "" && x !== undefined));
      const r = await api<{ access_token: string }>("/auth/register", { body });
      setToken(r.access_token); await reload(); router.push("/dashboard");
    } catch (e) { setErr(errMsg(e)); }
  });
  const e = f.formState.errors;
  return (
    <form onSubmit={go} className="mx-auto max-w-lg space-y-4 px-4 py-14"><h1 className="text-2xl font-semibold">Register your business</h1>
      <Field label="Business name" error={e.business_name?.message}><Input {...f.register("business_name")} /></Field>
      <Field label="Your name" error={e.owner_name?.message}><Input {...f.register("owner_name")} /></Field>
      <Field label="Email" error={e.email?.message}><Input type="email" {...f.register("email")} /></Field>
      <Field label="Password" error={e.password?.message}><Input type="password" autoComplete="new-password" {...f.register("password")} /></Field>
      <div className="grid gap-4 sm:grid-cols-2"><Field label="Phone (optional)"><Input {...f.register("phone")} /></Field><Field label="GSTIN (optional)"><Input {...f.register("gstin")} /></Field></div>
      {err && <p role="alert" className="text-sm text-red-600">{err}</p>}
      <Button type="submit" className="w-full" disabled={f.formState.isSubmitting}>Create business</Button></form>
  );
}
