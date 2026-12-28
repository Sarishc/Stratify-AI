"use client";
import Link from "next/link";
import { useState } from "react";
import { AuthForm, Title } from "@/components/auth";
import { FormField, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export function RegisterForm() {
  const [email, setEmail] = useState("");
  return (
    <>
      <Title>Start your free trial</Title>
      <AuthForm action="Create account" run={(f) => { setEmail(String(f.get("email"))); return api("/auth/register", { body: { email: f.get("email"), password: f.get("password"), full_name: f.get("full_name") } }); }}
        onDone={<Notice tone="success"><p className="font-semibold">Check your email</p><p>We sent a link to {email}. Open it to confirm your address and finish signing up. It works for 24 hours.</p></Notice>}>
        {(err) => (<>
          <FormField label="Your name" error={err.full_name}>{(a) => <input {...a} name="full_name" autoComplete="name" required maxLength={120} className="input" />}</FormField>
          <FormField label="Work email" error={err.email}>{(a) => <input {...a} name="email" type="email" autoComplete="username" required className="input" />}</FormField>
          <FormField label="Password" hint="At least 10 characters. A few unrelated words work well." error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="new-password" required minLength={10} maxLength={128} className="input" />}</FormField>
          <p className="text-sm text-ink-soft">By creating an account you agree to the <Link className="link" href="/terms">terms</Link> and <Link className="link" href="/privacy">privacy policy</Link>.</p>
        </>)}
      </AuthForm>
      <p className="mt-6">Already have an account? <Link className="link" href="/login">Sign in</Link></p>
    </>
  );
}
