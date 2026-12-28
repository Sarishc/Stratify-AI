"use client";
import { useEffect, useState } from "react";
import { Button, Failed, useAction } from "./ui";

/** Tokens arrive after "#", which browsers do not send to servers, so they stay out of access logs. */
export function useHashToken() {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  useEffect(() => {
    const found = new URLSearchParams(location.hash.slice(1)).get("token");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- the fragment exists only in the browser
    setToken(found);
    if (found) history.replaceState(null, "", location.pathname);
  }, []);
  return token;
}

export function AuthForm({ action, run, children, onDone }: {
  action: string; run: (f: FormData) => Promise<unknown>; children: (fields: Record<string, string>) => React.ReactNode; onDone?: React.ReactNode;
}) {
  const { submit, busy, error, done, fields } = useAction(run);
  if (done && onDone) return <>{onDone}</>;
  return (
    <form className="space-y-5" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
      {children(fields)}
      {error != null && !Object.keys(fields).length && <Failed error={error} />}
      <Button type="submit" busy={busy} className="w-full">{action}</Button>
    </form>
  );
}

export const Title = ({ children }: { children: React.ReactNode }) => <h1 className="display mb-6 text-3xl">{children}</h1>;
