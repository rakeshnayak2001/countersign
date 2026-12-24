"use client";

import { AnimatePresence, motion } from "motion/react";
import { CircleCheck, OctagonAlert, PenLine } from "lucide-react";
import { useState } from "react";
import { money } from "@/lib/api";

/* These mirror apps/api/countersign/policy/policy.yaml. The real decision is always made there. */
const LIMIT = 50_000;
const TROUBLES = [
  { id: "bank", label: "Its bank details are different", why: "The invoice shows different bank details from the ones on file.", critical: true },
  { id: "twice", label: "We may have had it before", why: "This looks like an invoice we have already received.", critical: true },
  { id: "new", label: "The vendor is new", why: "The vendor was added less than 30 days ago.", critical: false },
  { id: "price", label: "The price is not what we agreed", why: "The invoice does not match what was ordered and received.", critical: false },
];

export function RulesTry() {
  const [amount, setAmount] = useState(32_000);
  const [on, setOn] = useState<string[]>([]);
  const found = TROUBLES.filter((t) => on.includes(t.id));
  const critical = found.some((t) => t.critical);
  // Like the real gate, only the reasons at the highest risk are given.
  const reasons = critical ? found.filter((t) => t.critical).map((t) => t.why) : [...found.map((t) => t.why), ...(amount > LIMIT ? ["The payment is above ₹50,000."] : [])];
  const result = critical
    ? { key: "critical", Icon: OctagonAlert, title: "Stops, and needs proof", text: "You approve it, type how you checked, and confirm you did.", look: "bg-stop text-white" }
    : reasons.length
      ? { key: "high", Icon: PenLine, title: "Stops for your signature", text: "One person looks at it and decides.", look: "bg-hold-wash text-hold" }
      : { key: "auto", Icon: CircleCheck, title: "Paid without bothering you", text: "It is small, it matches, and the Reviewer agrees.", look: "bg-ok-wash text-ok" };

  return (
    <div className="grid gap-6 md:grid-cols-2 md:gap-10">
      <div>
        <label className="block text-lg font-[640]" htmlFor="amount">An invoice for {money(amount * 100).replace(".00", "")}</label>
        <input id="amount" type="range" min={5000} max={200000} step={1000} value={amount} onChange={(e) => setAmount(Number(e.target.value))} aria-valuetext={money(amount * 100)} className="mt-4 h-6 w-full" />
        <fieldset className="mt-6">
          <legend className="text-lg font-[640]">What if…</legend>
          <div className="mt-3 space-y-2.5">
            {TROUBLES.map((t) => {
              const active = on.includes(t.id);
              return (
                <label key={t.id} className={`flex min-h-13 cursor-pointer items-center gap-3 rounded-xl px-4 transition-colors has-focus-visible:outline-3 has-focus-visible:outline-brand ${active ? "bg-brand-wash" : "bg-canvas hover:bg-line/60"}`}>
                  <input type="checkbox" className="sr-only" checked={active} onChange={() => setOn(active ? on.filter((x) => x !== t.id) : [...on, t.id])} />
                  <span aria-hidden="true" className={`flex h-7 w-12 items-center rounded-full p-1 transition-colors ${active ? "justify-end bg-brand" : "justify-start bg-[#8e94b3]"}`}><motion.span layout className="size-5 rounded-full bg-white" /></span>
                  <span className="font-[580]">{t.label}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
      </div>
      <div aria-live="polite" className="relative min-h-80">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div key={result.key} initial={{ opacity: 0, scale: 0.94, y: 18 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }} className={`flex h-full flex-col rounded-[20px] p-7 md:p-9 ${result.look}`}>
            <result.Icon className="size-11" strokeWidth={1.8} aria-hidden="true" />
            <p className="mt-6 text-3xl font-[740] leading-tight tracking-[-0.03em]">{result.title}</p>
            <p className="mt-3 text-lg">{result.text}</p>
            <ul className="mt-auto space-y-2 pt-6 font-[560]">{reasons.map((r) => <motion.li layout key={r} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}>{r}</motion.li>)}</ul>
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
