"use client";

import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { ICONS } from "./team";
import { VendorMark } from "./ui";

const CHAPTERS = [
  { who: "Extractor", title: "It reads the invoice", text: "The AI copies each value exactly as printed. Code then checks that every value really is on the page.", marks: ["number", "total", "account"], note: "Every value is on the page", ok: true },
  { who: "Matcher", title: "It checks the order", text: "Was it ordered? Did it arrive? Is the price right? There is one correct answer, so plain code does the comparing.", marks: ["order", "lines"], note: "Matches the order and delivery", ok: true },
  { who: "Investigator", title: "It finds what is wrong", text: "This account is not the one on file. The Investigator searches the records and finds nothing that explains it.", marks: ["account"], note: "Not the account on file", ok: false },
  { who: "Reviewer", title: "It takes a second look", text: "The Reviewer reads the document again without being told what the others found.", marks: ["total", "account"], note: "The Reviewer does not agree", ok: false },
];

/** What the agent found, for phones, where the moving invoice does not fit. */
function Found({ who, note, ok }: { who: string; note: string; ok: boolean }) {
  const Icon = ICONS[who]!;
  return (
    <p className={`mt-5 flex items-center gap-3 rounded-2xl px-4 py-3 text-white md:hidden ${ok ? "bg-brand" : "bg-stop"}`}>
      <Icon className="size-6 shrink-0" aria-hidden="true" /><span><span className="block text-sm">{who}</span><span className="block font-[660]">{note}</span></span>
    </p>
  );
}

/** One invoice, checked by the team as you scroll. */
export function Journey() {
  const [stage, setStage] = useState(0);
  const items = useRef<(HTMLElement | null)[]>([]);
  useEffect(() => {
    const seen = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) setStage(Number((e.target as HTMLElement).dataset.n));
    }, { rootMargin: "-48% 0px -48% 0px" });
    items.current.forEach((el) => el && seen.observe(el));
    return () => seen.disconnect();
  }, []);
  const now = CHAPTERS[stage]!;
  const lit = (name: string) => `-mx-1.5 rounded-md px-1.5 transition-colors duration-500 ${now.marks.includes(name) ? (now.ok ? "bg-brand-wash text-brand-deep" : name === "account" ? "bg-stop-wash text-stop" : "bg-brand-wash text-brand-deep") : ""}`;

  return (
    <div className="gap-16 md:grid md:grid-cols-2">
      <ol className="relative">
        {CHAPTERS.map((c, n) => (
          <li key={c.who} data-n={n} ref={(el) => { items.current[n] = el; }} className="flex flex-col justify-center border-line py-9 max-md:border-t md:min-h-[62vh] md:py-0">
            <div>
              <h2 className={`text-3xl transition-colors duration-500 md:text-[2.6rem] ${n === stage ? "" : "md:text-[#6a6f8c]"}`}>{c.title}</h2>
              <p className="mt-4 max-w-[30rem] text-lg text-soft">{c.text}</p>
              <Found who={c.who} note={c.note} ok={c.ok} />
            </div>
          </li>
        ))}
      </ol>
      <div className="max-md:hidden">
        <div className="sticky top-0 grid h-dvh place-items-center" aria-hidden="true">
          <div className="relative w-full max-w-[29rem]">
            <div className="relative overflow-hidden rounded-2xl border border-line bg-white p-8 shadow-window">
              <div className="flex items-center gap-3"><VendorMark name="Harbour Water Systems" size="size-11" /><p className="text-xl font-[720]">Harbour Water Systems</p></div>
              <div className="mt-6 grid grid-cols-[5rem_1fr] gap-y-1.5"><span className="text-soft">Invoice</span><span><span className={lit("number")}>HWS-2666</span></span><span className="text-soft">Order</span><span><span className={lit("order")}>PO-4066</span></span></div>
              <div className={`mt-6 ${lit("lines")}`}>
                {[["Corrugated box, medium", "31", "8,773.00"], ["Floor cleaner, 5 litre", "27", "8,775.00"], ["LED tube light, 18W", "18", "8,784.00"], ["Work gloves, large", "35", "8,785.00"]].map(([a, b, d]) => <p key={a} className="grid grid-cols-[1fr_2.5rem_6rem] border-t border-line py-2"><span>{a}</span><span className="text-right">{b}</span><span className="text-right">{d}</span></p>)}
              </div>
              <p className="flex justify-between border-t border-ink pt-3 text-lg font-[720]"><span>Total with tax</span><span className={lit("total")}>₹41,438.06</span></p>
              <p className="mt-6 text-sm text-soft">Pay to account</p><p className="text-lg font-[640]"><span className={lit("account")}>DEMO673302804271</span></p>
              {stage === 0 && <div className="scan" />}
            </div>
            <AnimatePresence mode="wait">
              <motion.div key={stage} initial={{ opacity: 0, y: 22, scale: 0.94 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -10 }} transition={{ type: "spring", duration: 0.45, bounce: 0.25 }} className={`absolute -bottom-[3.75rem] -left-8 rounded-2xl px-5 py-3.5 text-white shadow-window ${now.ok ? "bg-brand" : "bg-stop"}`}>
                <p className="text-sm font-[560] opacity-90">{now.who}</p><p className="text-lg font-[680]">{now.note}</p>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </div>
  );
}
