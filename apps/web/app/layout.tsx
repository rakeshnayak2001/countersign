import type { Metadata } from "next";
import "@fontsource-variable/literata";
import "@fontsource-variable/spline-sans-mono";
import "./globals.css";
import { Footer, Header } from "@/components/frame";

export const metadata: Metadata = {
  title: { default: "Countersign", template: "%s | Countersign" },
  description: "AI agents that process supplier invoices, and stop for a human signature before anything risky.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex min-h-dvh flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-ink focus:px-4 focus:py-2 focus:text-sheet">Skip to content</a>
        <Header />
        <main id="main" className="flex-1">{children}</main>
        <Footer />
      </body>
    </html>
  );
}
