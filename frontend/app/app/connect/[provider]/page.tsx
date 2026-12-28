"use client";
import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useFinish } from "@/components/accounting";
import { ButtonLink, Notice } from "@/components/ui";
import { ApiError } from "@/lib/api";

export default function Connect() {
  const { provider } = useParams<{ provider: string }>();
  const router = useRouter();
  const { start, error } = useFinish(provider.replace("-", "_"), () => router.replace("/app/settings/accounting"));
  useEffect(start, [start]);
  if (error == null) return <p role="status" className="py-10 text-ink-soft">Finishing the connection…</p>;
  return <div className="max-w-xl"><Notice tone="error">{error instanceof ApiError ? error.message : "The connection was not finished, because permission was not given. Nothing has changed."}</Notice><ButtonLink className="mt-4" href="/app/settings/accounting">Back to accounting</ButtonLink></div>;
}
