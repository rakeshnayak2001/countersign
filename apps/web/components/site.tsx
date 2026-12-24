"use client";

import { MotionConfig } from "motion/react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChartNoAxesColumn, Code, Inbox } from "lucide-react";
import { Logo } from "./ui";

const REPO = "https://github.com/rakeshnayak2001/countersign";

export function Motion({ children }: { children: React.ReactNode }) {
  return <MotionConfig reducedMotion="user" transition={{ type: "spring", bounce: 0.14, duration: 0.6 }}>{children}</MotionConfig>;
}

export function SiteHeader() {
  return (
    <header className="absolute inset-x-0 top-0 z-10">
      <nav aria-label="Main" className="mx-auto flex max-w-[78rem] items-center gap-x-7 px-5 py-5 font-[580] md:px-8">
        <Link href="/" className="mr-auto rounded-lg"><Logo /></Link>
        <Link href="/measurements" className="rounded py-2 hover:text-brand max-sm:hidden">Measurements</Link>
        <a href={REPO} className="rounded py-2 hover:text-brand max-sm:hidden">Code</a>
        <Link href="/desk" className="btn btn-main">Open the desk</Link>
      </nav>
    </header>
  );
}

/** The app around the desk: a side rail on wide screens, a bar on phones. */
export function AppFrame({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const item = (href: string, label: string, Icon: typeof Inbox) => {
    const here = path.startsWith(href);
    return (
      <Link href={href} aria-current={here ? "page" : undefined} className={`flex items-center gap-3 rounded-[10px] px-3 py-2.5 font-[600] ${here ? "bg-brand-wash text-brand-deep" : "text-soft hover:bg-canvas hover:text-ink"}`}>
        <Icon className="size-5" aria-hidden="true" /><span className="max-sm:sr-only">{label}</span>
      </Link>
    );
  };
  return (
    <div className="min-h-dvh bg-canvas lg:grid lg:grid-cols-[14.5rem_minmax(0,1fr)]">
      <header className="border-line bg-white max-lg:border-b lg:border-r">
        <nav aria-label="Main" className="flex items-center gap-1 px-3 py-3 lg:sticky lg:top-0 lg:h-dvh lg:flex-col lg:items-stretch lg:px-4 lg:py-6">
          <Link href="/" className="mr-auto rounded-lg px-1 lg:mb-7 lg:mr-0 lg:px-2"><Logo /></Link>
          {item("/desk", "Desk", Inbox)}
          {item("/measurements", "Measurements", ChartNoAxesColumn)}
          <a href={REPO} className="flex items-center gap-3 rounded-[10px] px-3 py-2.5 font-[600] text-soft hover:bg-canvas hover:text-ink"><Code className="size-5" aria-hidden="true" /><span className="max-sm:sr-only">Code</span></a>
          <p className="mt-auto px-2 text-sm leading-snug text-soft max-lg:hidden">Every company, invoice and payment here is fictional. No real money moves.</p>
        </nav>
      </header>
      <main id="main" className="min-w-0 px-4 py-6 sm:px-6 lg:px-9 lg:py-8">
        {children}
        <p className="mt-10 text-sm text-soft lg:hidden">Every company, invoice and payment here is fictional. No real money moves.</p>
      </main>
    </div>
  );
}
