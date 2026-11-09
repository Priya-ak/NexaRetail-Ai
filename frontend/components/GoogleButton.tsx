"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

declare global {
  interface Window {
    google?: { accounts: { id: { initialize: (c: unknown) => void; renderButton: (el: HTMLElement, o: unknown) => void } } };
  }
}

/** Google Identity Services button. Renders nothing unless the backend reports a GOOGLE_CLIENT_ID. */
export function GoogleButton({ text, onCredential, disabled }: { text: "signin_with" | "signup_with"; onCredential: (credential: string) => void; disabled?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const cb = useRef(onCredential);
  cb.current = onCredential;
  const [clientId, setClientId] = useState<string | null>(null);

  useEffect(() => { api<{ google_client_id: string | null }>("/auth/config").then((c) => setClientId(c.google_client_id)).catch(() => {}); }, []);
  useEffect(() => {
    if (!clientId || !box.current) return;
    const init = () => {
      if (!window.google || !box.current) return;
      window.google.accounts.id.initialize({ client_id: clientId, callback: (r: { credential: string }) => cb.current(r.credential) });
      box.current.innerHTML = "";
      window.google.accounts.id.renderButton(box.current, { theme: "outline", size: "large", text, shape: "rectangular", width: 320 });
    };
    if (window.google) { init(); return; }
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = init;
    document.head.appendChild(s);
  }, [clientId, text]);

  if (!clientId) return null;
  return (
    <div className={disabled ? "pointer-events-none opacity-50" : ""} aria-disabled={disabled}>
      <div className="my-4 flex items-center gap-3 text-xs text-slate-500"><span className="h-px flex-1 bg-slate-200" />or<span className="h-px flex-1 bg-slate-200" /></div>
      <div ref={box} />
    </div>
  );
}
