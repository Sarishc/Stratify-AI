import Link from "next/link";
import { ButtonLink, Logo } from "./ui";

const LINKS = [["/product", "How it works"], ["/pricing", "Pricing"], ["/security", "Security"], ["/help", "Help"]] as const;

export function SiteHeader() {
  return (
    <header className="bg-paper">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:bg-white focus:p-3">Skip to content</a>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-2 px-5 py-4">
        <Link href="/" className="text-ink"><Logo /></Link>
        <nav aria-label="Main" className="order-3 flex w-full gap-x-5 overflow-x-auto sm:order-none sm:w-auto sm:grow">
          {LINKS.map(([href, label]) => <Link key={href} href={href} className="whitespace-nowrap py-1 hover:underline hover:underline-offset-4">{label}</Link>)}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ButtonLink href="/login" kind="quiet" small>Sign in</ButtonLink>
          <ButtonLink href="/register" small>Start free trial</ButtonLink>
        </div>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t-4 border-double border-rule">
      <div className="mx-auto flex max-w-6xl flex-wrap justify-between gap-6 px-5 py-8 text-sm">
        <p className="max-w-sm text-ink-soft">Stratify AI reads financial documents and checks them. It never pays, sends or books anything by itself.</p>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-5 gap-y-2">
          {[...LINKS, ["/contact", "Contact"], ["/privacy", "Privacy"], ["/terms", "Terms"]].map(([href, label]) => <Link key={href} href={href!} className="hover:underline">{label}</Link>)}
        </nav>
      </div>
    </footer>
  );
}

export function PageTitle({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="bg-paper">
      <div className="mx-auto max-w-6xl px-5 pb-10 pt-8">
        <h1 className="display max-w-3xl text-3xl sm:text-4xl">{title}</h1>
        {children && <div className="mt-3 max-w-2xl text-lg text-ink-soft">{children}</div>}
      </div>
    </div>
  );
}
