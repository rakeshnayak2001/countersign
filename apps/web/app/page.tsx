import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { HeroDemo } from "@/components/hero-demo";
import { Journey } from "@/components/journey";
import { RulesTry } from "@/components/rules-try";
import { SiteHeader } from "@/components/site";
import { SixtyEight } from "@/components/sixty-eight";

export const metadata: Metadata = { title: "Countersign: AI agents that ask before they pay" };

const wide = "mx-auto max-w-[78rem] px-5 md:px-8";

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main id="main">
        <section className="bg-[linear-gradient(180deg,#e4e3ff_0%,#f1f1ff_46%,#fff_100%)] pb-28 pt-28 text-center md:pt-32">
          <div className={wide}>
            <h1 className="mx-auto max-w-[21ch] text-[clamp(2.75rem,5.6vw,4.75rem)] leading-[1] tracking-[-0.04em]">Invoices on autopilot. You sign the risky ones.</h1>
            <p className="mx-auto mt-5 max-w-[36rem] text-lg text-soft md:text-xl">AI agents read, match and check every supplier invoice. When something looks wrong, they stop and wait for you.</p>
            <Link href="/desk" className="btn btn-main mt-7 min-h-13 px-6 text-lg">Work 12 sample invoices<ArrowRight className="size-5" aria-hidden="true" /></Link>
            <div className="mt-11"><HeroDemo /></div>
          </div>
        </section>

        <section className={`${wide} py-16 md:py-10`}><Journey /></section>

        <section className="bg-brand py-24 text-white md:py-32">
          <div className={wide}>
            <h2 className="max-w-[18ch] text-4xl md:text-6xl">We made every agent wrong on purpose.</h2>
            <p className="mt-5 max-w-[38rem] text-lg text-[#dcdaff]">A script said yes to everything, on 68 risky test invoices. This shows what holds when the AI fails.</p>
            <div className="mt-16"><SixtyEight /></div>
            <Link href="/measurements" className="mt-14 inline-flex items-center gap-2 rounded font-[640] underline decoration-white/50 underline-offset-4 hover:decoration-white">See every test, including with real Gemini<ArrowRight className="size-5" aria-hidden="true" /></Link>
          </div>
        </section>

        <section className={`${wide} py-24 md:py-32`}>
          <h2 className="max-w-[20ch] text-4xl md:text-6xl">What needs your signature? Try the rules.</h2>
          <p className="mb-12 mt-5 max-w-[38rem] text-lg text-soft">The AI cannot change these. They are ordinary code, and they look up the facts in the company’s own records.</p>
          <RulesTry />
        </section>

        <section className={`${wide} pb-24`}>
          <div className="flex flex-wrap items-center justify-between gap-8 rounded-[24px] bg-canvas px-7 py-12 md:px-14 md:py-16">
            <div><h2 className="text-4xl md:text-5xl">Your desk is ready.</h2><p className="mt-3 text-lg text-soft">Twelve invoices are waiting. Some are hiding something. No sign-up.</p></div>
            <Link href="/desk" className="btn btn-main min-h-13 px-6 text-lg">Open the desk<ArrowRight className="size-5" aria-hidden="true" /></Link>
          </div>
        </section>
      </main>
      <footer className="border-t border-line"><p className={`${wide} py-7 text-soft`}>A portfolio project by <a className="link" href="https://rakeshnayak.vercel.app">Rakesh Nayak</a>. Every company, invoice and payment here is fictional. No real money moves.</p></footer>
    </>
  );
}
