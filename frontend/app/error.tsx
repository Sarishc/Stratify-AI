"use client";
import { Button } from "@/components/ui";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return <main className="mx-auto max-w-2xl px-5 py-20"><h1 className="display text-3xl">This page stopped working</h1><p className="my-4 text-ink-soft">Your documents are safe. Try again, and contact us if it keeps happening.</p><Button onClick={reset}>Try again</Button></main>;
}
