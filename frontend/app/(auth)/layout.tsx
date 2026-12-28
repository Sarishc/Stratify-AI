import Link from "next/link";
import { Logo } from "@/components/ui";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col bg-paper">
      <header className="px-5 py-4 sm:px-8"><Link href="/" className="text-ink"><Logo /></Link></header>
      <main id="main" className="mx-auto w-full max-w-md px-5 py-8 sm:py-14">{children}</main>
    </div>
  );
}
