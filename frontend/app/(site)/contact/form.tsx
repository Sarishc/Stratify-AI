"use client";
import { Button, Failed, FormField, Notice, useAction } from "@/components/ui";
import { api } from "@/lib/api";

export function ContactForm() {
  const { submit, busy, error, done, fields } = useAction((f: FormData) =>
    api("/contact", { body: { name: f.get("name"), email: f.get("email"), company: f.get("company") || null, message: f.get("message") } }));
  if (done) return <Notice tone="success" className="max-w-lg">Thank you. We have your message and will reply by email.</Notice>;
  return (
    <form className="max-w-lg space-y-5" onSubmit={(e) => { e.preventDefault(); submit(new FormData(e.currentTarget)); }}>
      <FormField label="Your name" error={fields.name}>{(a) => <input {...a} name="name" className="input" autoComplete="name" required maxLength={120} />}</FormField>
      <FormField label="Work email" error={fields.email}>{(a) => <input {...a} name="email" type="email" className="input" autoComplete="email" required />}</FormField>
      <FormField label="Company (optional)" error={fields.company}>{(a) => <input {...a} name="company" className="input" autoComplete="organization" maxLength={120} />}</FormField>
      <FormField label="How can we help?" hint="Please do not include bank or card details." error={fields.message}>{(a) => <textarea {...a} name="message" className="input min-h-36" required minLength={10} maxLength={3000} />}</FormField>
      {error != null && !Object.keys(fields).length && <Failed error={error} />}
      <Button type="submit" busy={busy}>Send message</Button>
    </form>
  );
}
