import type { Metadata } from "next";
import Link from "next/link";
import { PageTitle } from "@/components/site";
import { ARTICLES } from "@/lib/help";

export const metadata: Metadata = { title: "Help" };

export default function Help() {
  return (<><PageTitle title="Help">Short guides to each part of Stratify.</PageTitle>
    <div className="mx-auto max-w-6xl px-5 py-10"><ul className="max-w-3xl">{ARTICLES.map((a) => <li key={a.slug} className="border-b border-rule py-4"><Link href={`/help/${a.slug}`} className="link text-lg font-semibold">{a.title}</Link><p className="text-ink-soft">{a.summary}</p></li>)}</ul>
      <p className="mt-8">Not here? <Link className="link" href="/contact">Contact us</Link></p></div></>);
}
