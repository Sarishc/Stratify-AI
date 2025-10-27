import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Stratify AI - Transform Financial Documents into Structured Insights",
  description: "AI-powered platform that transforms unstructured financial documents into structured, queryable, and compliance-ready insights.",
  keywords: "AI, document processing, financial documents, OCR, data extraction, compliance",
  authors: [{ name: "Stratify AI Team" }],
  creator: "Stratify AI",
  publisher: "Stratify AI",
  robots: "index, follow",
  openGraph: {
    type: "website",
    locale: "en_US",
    url: "https://stratify.ai",
    siteName: "Stratify AI",
    title: "Stratify AI - Transform Financial Documents into Structured Insights",
    description: "AI-powered platform that transforms unstructured financial documents into structured, queryable, and compliance-ready insights.",
  },
  twitter: {
    card: "summary_large_image",
    creator: "@stratifyai",
    title: "Stratify AI - Transform Financial Documents into Structured Insights",
    description: "AI-powered platform that transforms unstructured financial documents into structured, queryable, and compliance-ready insights.",
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#7c3aed",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="scroll-smooth">
      <body className={`${inter.className} bg-gray-900 text-white antialiased`}>
        <div className="min-h-screen flex flex-col">
          <Navbar />
          <main className="flex-1">
            {children}
          </main>
          <Footer />
        </div>
      </body>
    </html>
  );
}