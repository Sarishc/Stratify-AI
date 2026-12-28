import { SiteFooter, SiteHeader } from "@/components/site";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return <div className="flex min-h-dvh flex-col"><SiteHeader /><main id="main">{children}</main><SiteFooter /></div>;
}
