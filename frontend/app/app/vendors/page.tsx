"use client";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Heading } from "@/components/shell";
import { Empty, Failed, Loading, Scroll } from "@/components/ui";
import { useApi, type Vendor } from "@/lib/api";
import { amount, day } from "@/lib/format";

export default function Vendors() {
  const [q, setQ] = useState("");
  const search = useDeferredValue(q.trim());
  const { data, error, mutate } = useApi<Vendor[]>(`/vendors?limit=200${search ? `&q=${encodeURIComponent(search)}` : ""}`, { keepPreviousData: true });
  return (
    <>
      <Heading title="Vendors">Built from approved invoices and receipts. Totals stay in the currency they were billed in.</Heading>
      <label className="block max-w-sm pb-4"><span className="mb-1 block text-sm font-semibold">Search</span><input type="search" className="input" maxLength={100} value={q} onChange={(e) => setQ(e.target.value)} /></label>
      {error && <Failed error={error} retry={() => mutate()} />}
      {!data && !error && <Loading what="vendors" />}
      {data && !data.length && (search ? <Empty title="No vendor matches">Check the spelling, or clear the search.</Empty> : <Empty title="No vendors yet">A vendor is added when you approve its first document. <Link className="link" href="/app/documents?view=review">Review documents</Link></Empty>)}
      {data && data.length > 0 && <Scroll label="Vendors"><table className="data min-w-xl"><thead><tr><th scope="col">Vendor</th><th scope="col" className="num">Approved documents</th><th scope="col">Latest document</th><th scope="col" className="num">Total billed</th></tr></thead>
        <tbody>{data.map((v) => <tr key={v.id} className="hover:bg-paper"><td><Link className="link font-semibold" href={`/app/documents?vendor_id=${v.id}`}>{v.name}</Link></td><td className="num">{v.documents}</td><td>{day(v.last_document)}</td><td className="num">{v.totals.map((t) => <div key={t.currency} className="font-semibold">{amount(t.total, t.currency)}</div>)}</td></tr>)}</tbody></table></Scroll>}
    </>
  );
}
