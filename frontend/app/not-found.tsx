import { ButtonLink } from "@/components/ui";
import { SiteFooter, SiteHeader } from "@/components/site";

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col"><SiteHeader />
      <main id="main" className="mx-auto w-full max-w-6xl px-5 py-20"><h1 className="display text-3xl">There is no page at this address</h1><p className="my-4 text-ink-soft">The link may be old or mistyped.</p><ButtonLink href="/">Go to the home page</ButtonLink></main>
      <SiteFooter /></div>
  );
}
