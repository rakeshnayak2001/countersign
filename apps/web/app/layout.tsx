import type { Metadata } from "next";
import "@fontsource-variable/figtree";
import "./globals.css";
import { Motion } from "@/components/site";

export const metadata: Metadata = {
  title: { default: "Countersign: AI agents that ask before they pay", template: "%s | Countersign" },
  description: "AI agents that process supplier invoices, and stop for a human signature before anything risky.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <a href="#main" className="fixed left-3 top-3 z-50 -translate-y-20 rounded-[10px] bg-ink px-4 py-2 font-[600] text-white focus:translate-y-0">Skip to content</a>
        <Motion>{children}</Motion>
      </body>
    </html>
  );
}
