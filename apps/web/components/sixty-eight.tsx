"use client";

import { useInView } from "motion/react";
import { useRef } from "react";

/** The 68 risky test invoices, one mark each. With a lone agent all fall through the line. The gate holds them above it. */
export function SixtyEight() {
  const ref = useRef<HTMLDivElement>(null);
  const seen = useInView(ref, { once: true, amount: 0.5 });
  const side = (slips: boolean) => {
    const gone = slips && seen;
    return (
      <div>
        <div aria-hidden="true" className="relative">
          <div className="grid grid-cols-[repeat(17,minmax(0,1fr))] gap-2 pb-4">
            {Array.from({ length: 68 }, (_, i) => (
              <span
                key={i} className={`aspect-[3/4] rounded-[3px] transition-[transform,background-color] duration-700 ease-[cubic-bezier(0.55,0,0.3,1)] ${gone ? "translate-y-[calc(400%+3.625rem)] bg-[#ffb0a8]" : "bg-white"}`}
                style={{ transitionDelay: `${300 + ((i * 37) % 68) * 24}ms` }}
              />
            ))}
          </div>
          <div className={`h-0.5 ${slips ? "bg-white/45" : "bg-white"}`} />
          {/* The same space below the line on both sides, so the two pictures can be compared. */}
          <div className="grid grid-cols-[repeat(17,minmax(0,1fr))] gap-2 pt-4">{Array.from({ length: 68 }, (_, i) => <span key={i} className={`aspect-[3/4] rounded-[3px] ${slips ? "" : "bg-white/8"}`} />)}</div>
        </div>
        <p className="mt-6 text-3xl font-[740] tracking-[-0.03em] sm:text-4xl">{slips ? "All 68 paid" : "None paid"}</p>
        <p className="mt-2 max-w-[28rem] text-lg text-[#dcdaff]">{slips ? "One AI agent, with nothing to stop it when it is wrong." : "The full team, wrong in the same way. The rules held every one for a person."}</p>
      </div>
    );
  };
  return <div ref={ref} className="grid gap-12 md:grid-cols-2 md:gap-16">{side(true)}{side(false)}</div>;
}
