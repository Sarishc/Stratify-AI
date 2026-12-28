"use client";
import Link from "next/link";
import { AuthForm, Title } from "@/components/auth";
import { FormField, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export default function ForgotPassword() {
  return (
    <>
      <Title>Reset your password</Title>
      <AuthForm action="Send reset link" run={(f) => api("/auth/forgot-password", { body: { email: f.get("email") } })}
        onDone={<Notice tone="success">If that address has an account, a reset link is on its way.</Notice>}>
        {(err) => <FormField label="Email" error={err.email}>{(a) => <input {...a} name="email" type="email" autoComplete="username" required className="input" />}</FormField>}
      </AuthForm>
      <p className="mt-6"><Link className="link" href="/login">Back to sign in</Link></p>
    </>
  );
}
