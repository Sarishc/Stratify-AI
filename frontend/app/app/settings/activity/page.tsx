"use client";
import Link from "next/link";
import { useState } from "react";
import { Heading } from "@/components/shell";
import { Button, Failed, Loading, Scroll } from "@/components/ui";
import { describe } from "@/lib/activity";
import { useApi, type AuditPage } from "@/lib/api";
import { moment } from "@/lib/format";

const SIZE = 50;
export default function Activity() {
  const [page, setPage] = useState(0);
  const { data, error, mutate } = useApi<AuditPage>(`/audit-events?limit=${SIZE}&offset=${page * SIZE}`, { keepPreviousData: true });
  return (
    <>
      <Heading title="Activity log">Who did what, and when. Entries cannot be changed or removed.</Heading>
      {error && <Failed error={error} retry={() => mutate()} />}{!data && !error && <Loading what="activity" />}
      {data && <><Scroll label="Activity"><table className="data min-w-lg"><thead><tr><th scope="col">When</th><th scope="col">Who</th><th scope="col">What</th></tr></thead><tbody>{data.items.map((e) => <tr key={e.id}><td className="whitespace-nowrap">{moment(e.created_at)}</td><td>{e.actor_label}</td><td>{describe(e.action)}{e.entity_id && e.action.startsWith("document.") && !["document.deleted", "document.expired"].includes(e.action) && <> <Link className="link" href={`/app/documents/${e.entity_id}`}>Open</Link></>}</td></tr>)}</tbody></table></Scroll>
        {data.total > SIZE && <div className="flex items-center gap-3 py-4"><Button small kind="secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</Button><span className="text-sm">Page {page + 1} of {Math.ceil(data.total / SIZE)}</span><Button small kind="secondary" disabled={(page + 1) * SIZE >= data.total} onClick={() => setPage(page + 1)}>Older</Button></div>}</>}
    </>
  );
}
