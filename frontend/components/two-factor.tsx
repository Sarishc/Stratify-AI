"use client";
import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { api, ApiError, type RecoveryCodes, type TwoFactorSetup } from "@/lib/api";
import { Button, Dialog, Failed, FormField, Notice, useAction } from "./ui";

type A11y = { id: string; autoFocus?: boolean; "aria-describedby"?: string; "aria-invalid"?: boolean };
export const CodeInput = (a: A11y) => <input {...a} name="code" required autoComplete="one-time-code" autoCapitalize="none" spellCheck={false} maxLength={20} className="input !w-52 tracking-widest" />;
const PasswordInput = (a: A11y) => <input {...a} name="password" type="password" autoComplete="current-password" required className="input" />;

/** A failure that belongs to no field on the form. */
const General = ({ error, fields }: { error: unknown; fields: Record<string, string> }) => (error != null && !Object.keys(fields).length ? <Failed error={error} /> : null);

/** Password, then the code to scan, then the recovery codes. Nothing is on until the app has given a right code. */
export function SetUp({ onDone }: { onDone: () => void }) {
  const [setup, setSetup] = useState<TwoFactorSetup | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const begin = useAction(async (f: FormData) => setSetup(await api<TwoFactorSetup>("/auth/two-factor/setup", { body: { password: f.get("password") } })));
  const finish = useAction(async (f: FormData) => setCodes((await api<RecoveryCodes>("/auth/two-factor/enable", { body: { code: f.get("code") } })).recovery_codes));
  if (codes) return <Codes codes={codes} onDone={onDone} />;
  if (!setup) return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); begin.submit(new FormData(e.currentTarget)); }}>
      <p>You need an authenticator app on your phone, such as Google Authenticator, 1Password or Microsoft Authenticator.</p>
      <FormField label="Your password" error={begin.fields.password}>{(a) => <PasswordInput {...a} />}</FormField>
      <General {...begin} /><Button type="submit" busy={begin.busy}>Continue</Button></form>);
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); finish.submit(new FormData(e.currentTarget)); }}>
      <p>Scan this with the app.</p>
      <QRCodeSVG value={setup.address} size={176} marginSize={4} title="Code to scan with your authenticator app" />
      <p className="text-sm">Cannot scan it? Type this key into the app: <strong className="select-all break-all" data-testid="totp-secret">{setup.secret}</strong></p>
      <FormField label="Code from the app" hint="Six digits. A new one appears every 30 seconds." error={finish.fields.code}>{(a) => <CodeInput {...a} />}</FormField>
      <General {...finish} /><Button type="submit" busy={finish.busy}>Turn on</Button></form>);
}

export function Codes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-4">
      <p><strong>Save these recovery codes.</strong> Each one signs you in once if you lose your phone. They are not shown again.</p>
      <ul className="grid grid-cols-2 gap-x-6 gap-y-1 bg-paper p-4 font-semibold" data-testid="recovery-codes">{codes.map((c) => <li key={c} className="select-all">{c}</li>)}</ul>
      <div className="flex flex-wrap gap-3"><Button kind="secondary" onClick={() => navigator.clipboard.writeText(codes.join("\n")).then(() => setCopied(true), () => setCopied(false))}>{copied ? "Copied" : "Copy"}</Button><Button onClick={onDone}>I have saved them</Button></div>
    </div>);
}

/** Password and code, for turning it off or replacing the recovery codes. */
function Prove({ action, danger, run }: { action: string; danger?: boolean; run: (f: FormData) => Promise<unknown> }) {
  const { submit, busy, error, fields } = useAction(run);
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
      <FormField label="Your password" error={fields.password}>{(a) => <PasswordInput {...a} />}</FormField>
      <FormField label="Code from the app, or a recovery code" error={fields.code}>{(a) => <CodeInput {...a} />}</FormField>
      <General error={error} fields={fields} /><Button type="submit" kind={danger ? "danger" : "primary"} busy={busy}>{action}</Button></form>);
}

export function TwoFactor({ on, onChange }: { on: boolean; onChange: () => Promise<unknown> }) {
  const [dialog, setDialog] = useState<"on" | "off" | "codes" | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const close = async () => { setDialog(null); setCodes(null); await onChange(); };
  return (
    <section className="mt-10 max-w-md border-t border-rule pt-6"><h2 className="display text-xl">Two-factor sign-in</h2>
      {on ? (<><Notice tone="success" className="my-3">On. Signing in needs your password and a code from your phone.</Notice>
        <div className="flex flex-wrap gap-3"><Button kind="secondary" onClick={() => setDialog("codes")}>New recovery codes</Button><Button kind="secondary" onClick={() => setDialog("off")}>Turn off</Button></div></>)
        : (<><p className="mb-3 mt-2 text-ink-soft">Ask for a code from your phone as well as your password, so a stolen password is not enough.</p><Button onClick={() => setDialog("on")}>Set up</Button></>)}
      {dialog === "on" && <Dialog title="Set up two-factor sign-in" onClose={close}><SetUp onDone={close} /></Dialog>}
      {dialog === "off" && <Dialog title="Turn off two-factor sign-in?" onClose={close}><Prove action="Turn off" danger run={async (f) => { await api("/auth/two-factor/disable", { body: { password: f.get("password"), code: f.get("code") } }); await close(); }} /></Dialog>}
      {dialog === "codes" && <Dialog title="New recovery codes" onClose={close}>{codes ? <Codes codes={codes} onDone={close} /> : <><p className="mb-4">The old ones stop working.</p><Prove action="Make new codes" run={async (f) => setCodes((await api<RecoveryCodes>("/auth/two-factor/recovery-codes", { body: { password: f.get("password"), code: f.get("code") } })).recovery_codes)} /></>}</Dialog>}
    </section>);
}

export const needsCode = (e: unknown) => e instanceof ApiError && e.code === "two_factor_required";
