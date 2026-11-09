"use client";
import { useState } from "react";
import { Button, Field, Input } from "@/components/ui";
import { Hero, Section } from "@/components/Site";

export default function Page() {
  const [sent, setSent] = useState(false);
  return (<><Hero title="Contact us" sub="This demo has no mail backend; the form only confirms locally and sends nothing." /><Section>
    {sent ? <p className="rounded-md bg-emerald-50 p-4 text-emerald-800">Thanks - in a real deployment this message would be delivered to our team. Nothing was sent from this demo.</p> : (
      <form className="grid max-w-lg gap-3" onSubmit={(e) => { e.preventDefault(); setSent(true); }}>
        <Field label="Name"><Input required /></Field><Field label="Email"><Input type="email" required /></Field>
        <Field label="Message"><textarea className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm" rows={4} required /></Field><Button type="submit">Send</Button></form>)}</Section></>);
}
