import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ARTICLES } from "@/lib/help";

const find = async (params: Promise<{ slug: string }>) => { const { slug } = await params; return ARTICLES.find((a) => a.slug === slug); };

export async function generateMetadata({ params }: PageProps<"/help/[slug]">): Promise<Metadata> {
  const a = await find(params);
  return a ? { title: a.title, description: a.summary } : {};
}

export default async function Article({ params }: PageProps<"/help/[slug]">) {
  const a = await find(params);
  if (!a) notFound();
  return (
    <div className="mx-auto max-w-6xl px-5 py-10"><Link href="/help" className="link">All help</Link>
      <article className="prose mt-4"><h1 className="display text-3xl sm:text-4xl">{a.title}</h1>{a.body}</article></div>
  );
}
