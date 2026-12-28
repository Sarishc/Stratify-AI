"use client";
import Link from "next/link";
import { useState } from "react";
import { Heading } from "@/components/shell";
import { Button, Failed, Notice, useAction, Scroll } from "@/components/ui";
import { api, type Answer } from "@/lib/api";
import { moment } from "@/lib/format";

const IDEAS = ["Which vendors sent the most invoices this month?", "What invoices are awaiting approval?", "Total value of invoices last month", "Which invoices have inconsistent totals?"];

export default function Ask() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const { submit, busy, error } = useAction(async (q: string) => { setQuestion(q); setAnswer(null); setAnswer(await api<Answer>("/ask", { body: { question: q } })); });
  const ideas = answer && !answer.understood && answer.suggestions.length ? answer.suggestions : IDEAS;
  // Lists end with the document id, shown as a link in the first column.
  const linked = answer?.columns.at(-1) === "id";
  const columns = linked ? answer!.columns.slice(0, -1) : answer?.columns ?? [];
  return (
    <>
      <Heading title="Ask about your documents">Questions about vendors, totals, dates and status. Answers are calculated from your records, not written by AI, and each one says how it was understood.</Heading>
      <form className="flex max-w-3xl flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); submit(question); }}>
        <label className="min-w-64 grow"><span className="mb-1 block font-semibold">Your question</span><input className="input" value={question} onChange={(e) => setQuestion(e.target.value)} minLength={3} maxLength={300} required /></label>
        <Button type="submit" busy={busy}>Ask</Button>
      </form>
      <div className="mt-6" aria-live="polite">
        {error != null && <Failed error={error} />}
        {answer && !answer.understood && <Notice tone="query" className="max-w-3xl">{answer.interpretation}</Notice>}
        {answer?.understood && (
          <section aria-label="Answer">
            <p className="mb-4 border-l-4 border-carbon bg-carbon-wash px-4 py-3 max-w-3xl"><span className="font-semibold">Understood as:</span> {answer.interpretation}</p>
            {answer.rows.length === 0 ? <p>Nothing matches.{answer.interpretation.includes("approved") && " Only approved documents are counted unless you ask for others, for example “awaiting approval”."}</p> : (
              <Scroll label="Answer table" className="max-w-3xl"><table className="data"><thead><tr>{columns.map((c) => <th key={c} scope="col">{c}</th>)}</tr></thead>
                <tbody>{answer.rows.map((r, i) => <tr key={i}>{columns.map((_, j) => <td key={j}>{linked && j === 0 ? <Link className="link" href={`/app/documents/${r.at(-1)}`}>{r[j] ?? "No value"}</Link> : r[j] ?? ""}</td>)}</tr>)}</tbody></table></Scroll>)}
            <p className="mt-3 text-sm text-ink-soft">{answer.truncated && "Only the first 50 rows are shown. "}Calculated {moment(answer.asked_at)}. <Link className="link" href={`/app/documents?${new URLSearchParams(answer.source_filters)}`}>See the documents behind this</Link></p>
          </section>)}
      </div>
      <section className="mt-10 max-w-3xl"><h2 className="mb-1 font-bold">You can ask</h2><ul>{ideas.map((q) => <li key={q}><button type="button" className="link min-h-9 text-left" disabled={busy} onClick={() => submit(q)}>{q}</button></li>)}</ul></section>
    </>
  );
}
