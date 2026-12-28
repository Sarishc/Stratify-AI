"use client";
import { createContext, use, useCallback, useEffect, useState, type ReactNode } from "react";
import { useSWRConfig } from "swr";
import { api, ApiError, can, getOrg, setOrg, useApi, type Me, type Org, type Role } from "@/lib/api";
import { SetUp } from "./two-factor";
import { Button, Failed, FormField, Loading, Logo, useAction } from "./ui";

type Session = { me: Me; org: Org; allow: (r: Role) => boolean; switchOrg: (id: string) => void; refresh: () => Promise<unknown> };
const Context = createContext<Session | null>(null);

export function useSession(): Session {
  const s = use(Context);
  if (!s) throw new Error("useSession is only available inside the application");
  return s;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const { mutate: mutateAll } = useSWRConfig();
  const me = useApi<Me>("/auth/me", { revalidateOnFocus: true });
  useEffect(() => {
    if (me.error?.status === 401) location.assign(`/login?next=${encodeURIComponent(location.pathname + location.search)}`);
  }, [me.error]);
  useEffect(() => {
    if (!me.data) return;
    const known = me.data.organizations;
    if (known[0] && !known.some((o) => o.id === getOrg())) setOrg(known[0].id);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the chosen organization is kept in the browser
    setReady(known.length > 0);
  }, [me.data]);
  const org = useApi<Org>(ready ? "/organization" : null);
  const { mutate: mutateOrg } = org;
  const refresh = useCallback(() => mutateOrg(), [mutateOrg]);

  if (me.error) return me.error.status === 401 ? <Center><Loading what="sign-in page" /></Center> : <Center><Failed error={me.error} retry={() => me.mutate()} /></Center>;
  if (!me.data) return <Center><Loading what="your account" /></Center>;
  if (!me.data.organizations.length) return <CreateOrganization me={me.data} done={(m) => { const o = m.organizations.at(-1); if (o) setOrg(o.id); me.mutate(m, { revalidate: false }); }} />;
  if (org.error?.code === "two_factor_setup") return (
    <Center><h1 className="display mb-3 text-3xl">Set up two-factor sign-in</h1><p className="mb-6">{org.error.message}</p><SetUp onDone={() => { me.mutate(); org.mutate(); }} />
      {me.data.organizations.length > 1 && <p className="mt-6">Or open {me.data.organizations.filter((o) => o.id !== getOrg()).map((o) => <button key={o.id} type="button" className="link mr-3" onClick={() => { setOrg(o.id); location.assign("/app"); }}>{o.name}</button>)}</p>}
      <button type="button" className="link mt-6" onClick={signOut}>Sign out</button></Center>);
  if (org.error) return <Center><Failed error={org.error} retry={() => org.mutate()} /></Center>;
  if (!org.data) return <Center><Loading what="your organization" /></Center>;
  const switchOrg = (id: string) => { setOrg(id); mutateAll(() => true, undefined, { revalidate: false }); location.assign("/app"); };
  return <Context value={{ me: me.data, org: org.data, allow: (r) => can(org.data?.role, r), switchOrg, refresh }}>{children}</Context>;
}

const Center = ({ children }: { children: ReactNode }) => <main className="mx-auto max-w-md px-5 py-20">{children}</main>;

function CreateOrganization({ me, done }: { me: Me; done: (m: Me) => void }) {
  const { submit, busy, error, fields } = useAction(async (f: FormData) => done(await api<Me>("/organizations", { body: { name: f.get("name") } })));
  return (
    <div className="min-h-dvh bg-paper">
      <header className="px-5 py-4 sm:px-8"><Logo /></header>
      <main className="mx-auto max-w-md px-5 py-14">
        <h1 className="display text-3xl">Welcome, {me.full_name}</h1>
        <p className="mb-6 mt-2 text-ink-soft">Name the business whose documents you will process. You can invite colleagues and add other organizations later.</p>
        <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
          <FormField label="Organization name" error={fields.name}>{(a) => <input {...a} name="name" className="input" required maxLength={120} autoComplete="organization" />}</FormField>
          {error != null && !fields.name && <Failed error={error} />}
          <Button type="submit" busy={busy} className="w-full">Create organization</Button>
        </form>
        <button type="button" className="link mt-6" onClick={signOut}>Sign out</button>
      </main>
    </div>
  );
}

export async function signOut() {
  await api("/auth/logout", { method: "POST" }).catch((e) => { if (!(e instanceof ApiError && e.status === 401)) throw e; });
  localStorage.removeItem("stratify.org");
  location.assign("/login");
}
