import type { Metadata, Viewport } from "next";
import { connection } from "next/server";
import "@fontsource-variable/besley/wght.css";
import "@fontsource-variable/atkinson-hyperlegible-next/wght.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Stratify AI: invoices read, added up and checked", template: "%s | Stratify AI" },
  description: "Stratify reads invoices, receipts and purchase orders, checks the arithmetic, and shows you where every value came from.",
};
export const viewport: Viewport = { themeColor: "#edf4e9" };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  await connection(); // rendered per request, because each page carries its own script nonce
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
