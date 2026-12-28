"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AuthForm, Title, useHashToken } from "@/components/auth";
import { Button, Failed, FormField, Loading, Notice, useAction } from "@/components/ui";
import { api, setOrg, type InvitePreview, type Me } from "@/lib/api";

const article = (role: string) => (/^[ao]/.test(role) ? "an" : "a");

export default function Invite() {
  const token = useHashToken();
  const [state, setState] = useState<{ preview: InvitePreview; me: Me | null } | null>(null);
  const [error, setError] = useState<unknown>(null);
  useEffect(() => {
    if (!token) return;
    Promise.all([api<InvitePreview>("/invitations/preview", { body: { token } }), api<Me>("/auth/me").catch(() => null)])
      .then(([preview, me]) => setState({ preview, me }), setError);
  }, [token]);
  const join = async () => {
    await api("/invitations/accept", { body: { token } });
    const me = await api<Me>("/auth/me");
    const org = me.organizations.find((o) => o.name === state?.preview.organization) ?? me.organizations[0];
    if (org) setOrg(org.id);
    location.assign("/app");
  };
  const accept = useAction(join);
  if (token === undefined) return null;
  if (token === null) return <Notice tone="error">This invitation link is incomplete. Open it again from the email.</Notice>;
  if (error) return <><Title>Invitation</Title><Failed error={error} /></>;
  if (!state) return <Loading what="invitation" />;
  const { preview, me } = state;
  return (
    <>
      <Title>Join {preview.organization}</Title>
      <p className="mb-6">You are invited as {article(preview.role)} {preview.role}, using {preview.email}.</p>
      {me?.email === preview.email ? (<>{accept.error != null && <div className="mb-4"><Failed error={accept.error} /></div>}<Button className="w-full" busy={accept.busy} onClick={() => accept.submit()}>Accept invitation</Button></>)
        : me ? <Notice tone="query">You are signed in as {me.email}. <button type="button" className="link" onClick={async () => { await api("/auth/logout", { method: "POST" }); setState({ preview, me: null }); }}>Sign out</button> to accept this invitation.</Notice>
          : preview.account_exists ? (
            <AuthForm action="Sign in and accept" run={async (f) => { await api("/auth/login", { body: { email: preview.email, password: f.get("password") } }); await join(); }}>
              {(err) => <FormField label="Password" error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />}</FormField>}
            </AuthForm>
          ) : (
            <AuthForm action="Create account and join" run={async (f) => { await api("/auth/register", { body: { email: preview.email, password: f.get("password"), full_name: f.get("full_name"), invite_token: token } }); location.assign("/app"); }}>
              {(err) => (<>
                <FormField label="Your name" error={err.full_name}>{(a) => <input {...a} name="full_name" autoComplete="name" required maxLength={120} className="input" />}</FormField>
                <FormField label="Password" hint="At least 10 characters." error={err.password}>{(a) => <input {...a} name="password" type="password" autoComplete="new-password" required minLength={10} maxLength={128} className="input" />}</FormField>
              </>)}
            </AuthForm>)}
      <p className="mt-6"><Link className="link" href="/">Not now</Link></p>
    </>
  );
}
