"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthForm, Title } from "@/components/auth";
import { CodeInput, needsCode } from "@/components/two-factor";
import { FormField, Notice } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { safeNext } from "@/lib/format";

export function LoginForm({ next }: { next: string | null }) {
  const [unverified, setUnverified] = useState<string | null>(null);
  const [code, setCode] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <>
      <Title>{code ? "Enter your code" : "Sign in"}</Title>
      <AuthForm action="Sign in" run={async (f) => {
        try {
          await api("/auth/login", { body: { email: f.get("email"), password: f.get("password"), code: f.get("code") || null } });
          location.assign(safeNext(next)); // a full load, so nothing from an earlier session is kept in memory
        } catch (e) {
          if (needsCode(e) && !code) { setCode(true); return; }
          setUnverified(e instanceof ApiError && e.code === "email_unverified" ? String(f.get("email")) : null);
          throw e;
        }
      }}>
        {(err) => (<>
          <div className={code ? "hidden" : "space-y-5"}><FormField label="Email" error={err.email}>{(a) => <input {...a} name="email" type="email" autoComplete="username" required className="input" />}</FormField>
          <FormField label="Password" error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />}</FormField></div>
          {code && <FormField label="Code from your authenticator app" hint="Or one of your recovery codes." error={err.code}>{(a) => <CodeInput {...a} autoFocus />}</FormField>}
        </>)}
      </AuthForm>
      {unverified && (sent ? <Notice tone="success" className="mt-4">A new link is on its way to {unverified}.</Notice>
        : <button type="button" className="link mt-4 font-semibold" onClick={async () => { await api("/auth/resend-verification", { body: { email: unverified } }).then(() => setSent(true), () => {}); }}>Send the confirmation email again</button>)}
      <p className="mt-6 flex flex-wrap justify-between gap-3"><Link className="link" href="/forgot-password">Forgot your password?</Link><Link className="link" href="/register">Create an account</Link></p>
    </>
  );
}
