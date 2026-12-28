"use client";
import Link from "next/link";
import { AuthForm, Title, useHashToken } from "@/components/auth";
import { FormField, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export default function VerifyEmail() {
  const token = useHashToken();
  if (token === undefined) return null;
  return (
    <>
      <Title>Confirm your email</Title>
      {token === null ? <Notice tone="error">This link is incomplete. Open it again from the email, or <Link className="link" href="/login">sign in</Link> to get a new one.</Notice> : (
        <AuthForm action="Confirm and sign in" run={async (f) => { await api("/auth/verify-email", { body: { token, password: f.get("password") } }); location.assign("/app"); }}>
          {(err) => <FormField label="Password" hint="The one you chose when you signed up. This proves the account is yours." error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />}</FormField>}
        </AuthForm>)}
      {token && <p className="mt-6">Did not sign up, or do not know the password? <Link className="link" href="/forgot-password">Set a new one</Link></p>}
    </>
  );
}
