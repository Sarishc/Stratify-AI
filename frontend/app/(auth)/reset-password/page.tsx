"use client";
import Link from "next/link";
import { AuthForm, Title, useHashToken } from "@/components/auth";
import { FormField, Notice } from "@/components/ui";
import { api } from "@/lib/api";

export default function ResetPassword() {
  const token = useHashToken();
  if (token === undefined) return null;
  return (
    <>
      <Title>Choose a new password</Title>
      {token === null ? <Notice tone="error">This link is incomplete. <Link className="link" href="/forgot-password">Ask for a new one</Link>.</Notice> : (
        <AuthForm action="Save new password" run={(f) => api("/auth/reset-password", { body: { token, password: f.get("password") } })}
          onDone={<Notice tone="success">Your password is changed and every other session is signed out. <Link className="link" href="/login">Sign in</Link></Notice>}>
          {(err) => <FormField label="New password" hint="At least 10 characters." error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="new-password" required minLength={10} maxLength={128} className="input" />}</FormField>}
        </AuthForm>)}
    </>
  );
}
