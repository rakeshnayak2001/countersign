"use client";

import { AnimatePresence, motion, useInView, useReducedMotion } from "motion/react";
import { Check, Pause, Play, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Signature } from "./signature";
import { Pill, VendorMark } from "./ui";

/* One short story, told in steps: a routine invoice is paid, then a risky one stops. */
const STEPS = ["start", "read-1", "paid-1", "read-2", "found", "stopped", "signed", "paid-2"] as const;
type Step = (typeof STEPS)[number];
const LASTS: Record<Step, number> = { start: 900, "read-1": 1900, "paid-1": 1300, "read-2": 1900, found: 1500, stopped: 5200, signed: 1300, "paid-2": 2600 };

const BILLS = [
  { vendor: "Kestrel Office Supply", number: "KOS-2615", total: "₹16,643.90", account: "DEMO338107264915", lines: [["Printer ink, black", "9,410.00"], ["Work gloves, large", "4,695.00"]] },
  { vendor: "Harbour Water Systems", number: "HWS-2666", total: "₹41,438.06", account: "DEMO673302804271", lines: [["Corrugated box, medium", "17,548.00"], ["LED tube light, 18W", "17,569.00"]] },
];

export function HeroDemo() {
  const still = useReducedMotion();
  const box = useRef<HTMLDivElement>(null);
  const visible = useInView(box);
  const [n, setN] = useState(0);
  const [playing, setPlaying] = useState(true);
  const step: Step = still && n < 5 ? "stopped" : STEPS[n]!;
  const at = STEPS.indexOf(step);

  useEffect(() => {
    if (!playing || !visible || (still && n < 6)) return;
    const timer = setTimeout(() => setN((n + 1) % STEPS.length), LASTS[STEPS[n]!]);
    return () => clearTimeout(timer);
  }, [n, playing, still, visible]);

  const second = at >= 3;
  const bill = BILLS[second ? 1 : 0]!;
  const reading = step === "read-1" || step === "read-2";
  const flagged = at >= 4;
  const paid = step === "paid-1" || step === "paid-2";
  const sign = () => { setN(6); setPlaying(true); };

  const state = (i: number) => {
    if (i === 0) return at >= 2 ? <Pill tone="ok">Paid</Pill> : at === 1 ? <Pill tone="brand">Reading</Pill> : <Pill tone="plain">New</Pill>;
    return at === 7 ? <Pill tone="ok">Paid</Pill> : at >= 4 ? <Pill tone="stop">Needs you</Pill> : at === 3 ? <Pill tone="brand">Reading</Pill> : <Pill tone="plain">New</Pill>;
  };

  return (
    <div ref={box} role="group" aria-label="A short animated example of Countersign" className="relative mx-auto w-full max-w-[70rem] text-left">
      <div className="overflow-hidden rounded-[20px] border border-line bg-white shadow-window">
        <div className="grid md:h-[26rem] md:grid-cols-[15.5rem_minmax(0,1fr)_19rem]">
          <ul className="border-line p-3 max-md:hidden md:border-r">
            {BILLS.map((row, i) => (
              <li key={row.vendor} className={`mb-1 rounded-xl p-3 transition-colors duration-500 ${(second ? 1 : 0) === i ? "bg-canvas" : ""}`}>
                <div className="flex items-center gap-2.5"><VendorMark name={row.vendor} /><div className="min-w-0"><p className="truncate font-[640]">{row.vendor}</p><p className="text-sm text-soft">{row.total}</p></div></div>
                <motion.div key={`${i}${at >= 2}${at >= 4}${at === 7}`} initial={{ opacity: 0, y: 5 }} animate={{ opacity: 1, y: 0 }} className="mt-2">{state(i)}</motion.div>
              </li>
            ))}
          </ul>

          <div className="relative grid place-items-start justify-center overflow-hidden bg-canvas px-5 pt-7 max-md:h-[19rem]">
            <AnimatePresence mode="popLayout" initial={false}>
              <motion.div key={bill.number} initial={{ y: 90, opacity: 0, rotate: 2.5 }} animate={{ y: 0, opacity: 1, rotate: 0 }} exit={{ y: -70, opacity: 0, rotate: -2 }} transition={{ duration: 0.65, ease: [0.16, 1, 0.3, 1] }} className="relative w-[min(23rem,82vw)] overflow-hidden rounded-t-lg bg-white p-6 pb-16 shadow-panel">
                <p className="text-lg font-[720]">{bill.vendor}</p>
                <p className="text-sm text-soft">Invoice {bill.number}</p>
                <div className="mt-5 text-[0.95rem]">
                  {bill.lines.map(([item, amount]) => <p key={item} className="flex justify-between border-t border-line py-2"><span>{item}</span><span>{amount}</span></p>)}
                  <p className="flex justify-between border-t border-ink pt-2 font-[700]"><span>Total with tax</span><span>{bill.total}</span></p>
                </div>
                <p className="mt-5 text-sm text-soft">Pay to account</p>
                <p className={`-mx-2 w-fit rounded-md px-2 py-0.5 font-[620] transition-colors duration-500 ${second && flagged && at < 7 ? "bg-stop-wash text-stop" : ""}`}>{bill.account}</p>
                {reading && <div className="scan" />}
                <AnimatePresence>
                  {paid && (
                    <motion.p initial={{ scale: 1.9, opacity: 0, rotate: -20 }} animate={{ scale: 1, opacity: 1, rotate: -9 }} exit={{ opacity: 0 }} transition={{ type: "spring", duration: 0.45, bounce: 0.3 }} className="absolute bottom-7 right-6 rounded-lg border-[3px] border-ok bg-white/85 px-4 py-1 text-2xl font-[800] text-ok">Paid</motion.p>
                  )}
                </AnimatePresence>
              </motion.div>
            </AnimatePresence>
          </div>

          <div className="relative border-line p-5 text-left max-md:border-t md:border-l">
            <AnimatePresence mode="wait" initial={false}>
              {step === "stopped" || step === "signed" ? (
                <motion.div key="ask" initial={{ x: 36, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ opacity: 0 }} className="flex h-full flex-col">
                  <p className="text-xl font-[720] tracking-[-0.02em]">Pay ₹41,438.06?</p>
                  <p className="mt-3 rounded-[10px] bg-stop-wash p-3 text-[0.95rem] font-[540] text-stop">The invoice shows different bank details from the ones on file.</p>
                  <div className="mt-auto pt-4"><Signature signed={step === "signed"} label="Your signature" /></div>
                  <button className="btn btn-main mt-3 w-full" onClick={sign} disabled={step === "signed"}>Sign and pay</button>
                </motion.div>
              ) : (
                <motion.div key={`checks${second}`} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
                  <p className="text-xl font-[720] tracking-[-0.02em]">{step === "paid-2" ? "Paid to the account on file" : "The agents check it"}</p>
                  <ul className="mt-4 space-y-1">
                    {[["Read from the page", 1], ["Matches the order", 2], ["Account on file", 2], ["Second look agrees", 2]].map(([label, after], i) => {
                      const local = second ? at - 2 : at;
                      const done = local >= (after as number);
                      const bad = second && i > 1 && done && at < 7;
                      return (
                        <motion.li key={label} className="flex items-center gap-3 rounded-lg py-1.5" animate={{ opacity: done ? 1 : 0.72 }}>
                          <motion.span key={String(done)} initial={{ scale: 0.4 }} animate={{ scale: 1 }} transition={{ type: "spring", bounce: 0.45, delay: done ? i * 0.13 : 0 }} className={`grid size-7 place-items-center rounded-full ${!done ? "bg-canvas" : bad ? "bg-stop-wash text-stop" : "bg-ok-wash text-ok"}`}>
                            {done && (bad ? <TriangleAlert className="size-4" /> : <Check className="size-4" strokeWidth={3} />)}
                          </motion.span>
                          <span className="font-[560]">{label}</span>
                        </motion.li>
                      );
                    })}
                  </ul>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </div>
      {!still && (
        <button onClick={() => setPlaying(!playing)} className="absolute -bottom-14 right-0 inline-flex min-h-11 items-center gap-2 rounded-lg px-3 font-[580] text-soft hover:text-ink">
          {playing ? <Pause className="size-4" aria-hidden="true" /> : <Play className="size-4" aria-hidden="true" />}{playing ? "Pause the example" : "Play the example"}
        </button>
      )}
    </div>
  );
}
