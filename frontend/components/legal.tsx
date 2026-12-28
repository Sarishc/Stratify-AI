import { PageTitle } from "./site";

export function Legal({ title, children }: { title: string; children: React.ReactNode }) {
  return (<><PageTitle title={title} /><div className="mx-auto max-w-6xl px-5 py-8">
    <p className="max-w-2xl border-l-4 border-query bg-query-wash px-4 py-3"><strong>Draft.</strong> This text has not been reviewed by a lawyer and is not in force. Text in [brackets] still has to be decided.</p>
    <article className="prose">{children}</article></div></>);
}
