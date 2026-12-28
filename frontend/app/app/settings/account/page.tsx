"use client";
import { useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { CodeInput, TwoFactor } from "@/components/two-factor";
import { Button, Dialog, Failed, FormField, Notice, useAction } from "@/components/ui";
import { api } from "@/lib/api";

export default function Account() {
  const { me } = useSession();
  const { mutate } = useSWRConfig();
  const [deleting, setDeleting] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const reload = () => mutate((k) => Array.isArray(k) && k[1] === "/auth/me");
  const name = useAction(async (f: FormData) => { await api("/auth/me", { method: "PATCH", body: { full_name: f.get("full_name") } }); await reload(); });
  const password = useAction(async (f: FormData) => { await api("/auth/change-password", { body: { current_password: f.get("current"), new_password: f.get("new") } }); form.current?.reset(); });
  const remove = useAction(async (f: FormData) => { await api("/auth/delete-account", { body: { password: f.get("password"), code: f.get("code") } }); localStorage.removeItem("stratify.org"); location.assign("/"); });
  return (
    <>
      <Heading title="Your account">{me.email}</Heading>
      <form className="max-w-md space-y-4" onSubmit={(e) => { e.preventDefault(); name.submit(new FormData(e.currentTarget)); }}>
        <FormField label="Your name" error={name.fields.full_name}>{(a) => <input {...a} name="full_name" required maxLength={120} autoComplete="name" defaultValue={me.full_name} className="input" />}</FormField>
        {name.error != null && !name.fields.full_name && <Failed error={name.error} />}{name.done && <Notice tone="success">Name saved.</Notice>}<Button type="submit" busy={name.busy}>Save name</Button></form>
      <form ref={form} className="mt-10 max-w-md space-y-4 border-t border-rule pt-6" onSubmit={(e) => { e.preventDefault(); password.submit(new FormData(e.currentTarget)); }}><h2 className="display text-xl">Change password</h2>
        <input type="hidden" autoComplete="username" value={me.email} readOnly />
        <FormField label="Current password" error={password.fields.current_password}>{(a) => <input {...a} name="current" type="password" autoComplete="current-password" required className="input" />}</FormField>
        <FormField label="New password" hint="At least 10 characters. Other sessions are signed out." error={password.fields.new_password}>{(a) => <input {...a} name="new" type="password" autoComplete="new-password" required minLength={10} maxLength={128} className="input" />}</FormField>
        {password.error != null && !Object.keys(password.fields).length && <Failed error={password.error} />}{password.done && <Notice tone="success">Password changed.</Notice>}<Button type="submit" busy={password.busy}>Change password</Button></form>
      <TwoFactor on={me.two_factor} onChange={reload} />
      <section className="mt-10 max-w-md border-t border-rule pt-6"><h2 className="display text-xl">Delete your account</h2><p className="mb-3 mt-2 text-ink-soft">Organizations where you are the only member are deleted with it, including their documents.</p><Button kind="danger" onClick={() => setDeleting(true)}>Delete account</Button></section>
      {deleting && <Dialog title="Delete your account?" onClose={() => setDeleting(false)}><form className="space-y-4" onSubmit={(e) => { e.preventDefault(); remove.submit(new FormData(e.currentTarget)); }}><p>This cannot be undone.</p>
        <FormField label="Your password" error={remove.fields.password}>{(a) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />}</FormField>{me.two_factor && <FormField label="Code from your authenticator app" error={remove.fields.code}>{(a) => <CodeInput {...a} />}</FormField>}{remove.error != null && !Object.keys(remove.fields).length && <Failed error={remove.error} />}
        <div className="flex justify-end gap-3"><Button kind="secondary" onClick={() => setDeleting(false)}>Cancel</Button><Button type="submit" kind="danger" busy={remove.busy}>Delete permanently</Button></div></form></Dialog>}
    </>
  );
}
