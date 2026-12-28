"use client";
import { useRef, useState } from "react";
import { useSession } from "@/components/session";
import { Heading } from "@/components/shell";
import { Button, Confirm, Failed, FormField, Loading, Notice, useAction, Scroll } from "@/components/ui";
import { api, useApi, type Invite, type Member, type Role } from "@/lib/api";
import { day } from "@/lib/format";

const ROLES: [Role, string, string][] = [["viewer", "Viewer", "Sees documents and exports them"], ["reviewer", "Reviewer", "Also uploads, corrects, approves and rejects"], ["admin", "Administrator", "Also deletes documents and manages people and settings"], ["owner", "Owner", "Also manages billing and can delete the organization"]];

export default function Members() {
  const { me, org, allow, refresh } = useSession();
  const admin = allow("admin");
  const members = useApi<Member[]>("/members");
  const invites = useApi<Invite[]>(admin ? "/invitations" : null);
  const [removing, setRemoving] = useState<Member | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const form = useRef<HTMLFormElement>(null);
  const reload = () => Promise.all([members.mutate(), invites.mutate(), refresh()]);
  const invite = useAction(async (f: FormData) => { await api("/invitations", { body: { email: f.get("email"), role: f.get("role") } }); setSent(String(f.get("email"))); form.current?.reset(); await reload(); });
  const role = useAction(async (id: string, r: string) => { try { await api(`/members/${id}`, { method: "PATCH", body: { role: r } }); } finally { await reload(); } });
  const revoke = useAction(async (id: string) => { await api(`/invitations/${id}`, { method: "DELETE" }); await reload(); });
  const choices = ROLES.filter(([r]) => r !== "owner" || allow("owner"));
  return (
    <>
      <Heading title="People">{org.plan.seats_used} of {org.plan.seats_limit} places used on the {org.plan.name} plan, counting open invitations.</Heading>
      {members.error && <Failed error={members.error} retry={() => members.mutate()} />}
      {!members.data && !members.error && <Loading what="people" />}
      {(role.error ?? revoke.error) != null && <div className="mb-4"><Failed error={role.error ?? revoke.error} /></div>}
      {members.data && <Scroll label="People"><table className="data min-w-xl"><thead><tr><th scope="col">Name</th><th scope="col">Role</th><th scope="col">Two-factor</th><th scope="col">Joined</th><th><span className="sr-only">Actions</span></th></tr></thead>
        <tbody>{members.data.map((m) => (
          <tr key={m.user_id}><td><strong>{m.full_name}</strong>{m.user_id === me.id && " (you)"}<div className="break-all text-sm text-ink-soft">{m.email}</div></td>
            <td>{admin && (m.role !== "owner" || allow("owner")) ? <select aria-label={`Role of ${m.full_name}`} className="input !min-h-9 !w-auto !py-1" disabled={role.busy} value={m.role} onChange={(e) => role.submit(m.user_id, e.target.value)}>{choices.map(([r, label]) => <option key={r} value={r}>{label}</option>)}</select> : ROLES.find(([r]) => r === m.role)?.[1]}</td>
            <td>{m.two_factor ? "On" : "Off"}</td>
            <td className="whitespace-nowrap">{day(m.joined_at)}</td>
            <td className="text-right">{(m.user_id === me.id || (admin && (m.role !== "owner" || allow("owner")))) && <button type="button" className="link" onClick={() => setRemoving(m)}>{m.user_id === me.id ? "Leave" : "Remove"}</button>}</td></tr>))}</tbody></table></Scroll>}
      {admin && (<section className="mt-10"><h2 className="display text-xl">Invite someone</h2>
        <form ref={form} className="mt-3 max-w-xl space-y-4" onSubmit={(e) => { e.preventDefault(); setSent(null); invite.submit(new FormData(e.currentTarget)); }}>
          <FormField label="Email" error={invite.fields.email}>{(a) => <input {...a} name="email" type="email" required className="input" />}</FormField>
          <FormField label="Role">{(a) => <select {...a} name="role" defaultValue="reviewer" className="input">{choices.map(([r, label, what]) => <option key={r} value={r}>{label}: {what}</option>)}</select>}</FormField>
          {invite.error != null && !invite.fields.email && <Failed error={invite.error} />}{sent && <Notice tone="success">Invitation sent to {sent}. It works for 7 days.</Notice>}
          <Button type="submit" busy={invite.busy}>Send invitation</Button></form>
        {!!invites.data?.length && (<><h3 className="mb-1 mt-8 font-bold">Open invitations</h3><ul className="border-t border-rule">{invites.data.map((i) => <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-rule py-2"><span className="break-all">{i.email}, {ROLES.find(([r]) => r === i.role)?.[1].toLowerCase()}, until {day(i.expires_at)}</span><button type="button" className="link" disabled={revoke.busy} onClick={() => revoke.submit(i.id)}>Withdraw</button></li>)}</ul></>)}
      </section>)}
      {removing && <Confirm title={removing.user_id === me.id ? `Leave ${org.name}?` : `Remove ${removing.full_name}?`} action={removing.user_id === me.id ? "Leave" : "Remove"} onClose={() => setRemoving(null)}
        run={async () => { await api(`/members/${removing.user_id}`, { method: "DELETE" }); if (removing.user_id === me.id) { localStorage.removeItem("stratify.org"); location.assign("/app"); } else await reload(); }}><p>{removing.user_id === me.id ? "You lose access at once. An administrator can invite you again." : "They lose access at once. Their past corrections and approvals stay in the history."}</p></Confirm>}
    </>
  );
}
