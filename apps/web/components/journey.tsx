"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Signature } from "./signature";

const CHAPTERS = [
  { title: "It is read", text: "The Extractor copies each value exactly as printed. Code then checks that every value really is on the page.", marks: ["number", "total", "account"], note: "Every value is on the page" },
  { title: "It is matched", text: "Was this ordered? Did it arrive? Is the price right? There is one correct answer, so plain code does the comparing.", marks: ["order", "lines"], note: "Matches the order and the delivery" },
  { title: "Something is off", text: "The account on this invoice is not the one on file. The Investigator looks through the records and finds nothing that explains it.", marks: ["account"], stop: true, note: "Not the account on file" },
  { title: "A second look", text: "The Reviewer reads the document again without being told what the others found. It has to copy the numbers itself, to prove it looked.", marks: ["total", "account"], stop: true, note: "The Reviewer does not agree" },
  { title: "It stops here", text: "The rules say new bank details need a person, so the invoice waits. It can wait for days, and a server restart won’t lose it.", marks: [], note: "Waiting for a signature" },
];

/** One invoice travels through the team as you scroll, then waits to be signed. */
export function Journey() {
  const [stage, setStage] = useState(-1);
  const [signed, setSigned] = useState(false);
  const chapters = useRef<(HTMLElement | null)[]>([]);

  useEffect(() => {
    const seen = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const n = Number((entry.target as HTMLElement).dataset.n);
          if (entry.isIntersecting) setStage(n);
          else if (n === 0 && entry.boundingClientRect.top > 0) setStage(-1);
        }
      },
      { rootMargin: "-55% 0px -40% 0px" },
    );
    chapters.current.forEach((element) => element && seen.observe(element));
    return () => seen.disconnect();
  }, []);

  const chapter = CHAPTERS[stage];
  const mark = (name: string) =>
    chapter?.marks.includes(name) ? `mark ${chapter.stop && name === "account" ? "mark-stop" : "mark-on"}` : "mark";
  const last = stage === CHAPTERS.length - 1;

  return (
    <div className="mx-auto max-w-[84rem] px-5 md:grid md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:gap-16 md:px-8">
      <div className="md:order-2">
        <div className="z-[1] pt-8 md:sticky md:top-0 md:flex md:h-dvh md:items-center md:pt-0 max-md:hidden">
          <Sheet mark={mark} note={signed ? "Signed. Paid to the account on file" : chapter?.note} stop={!!chapter?.stop && !signed} last={last} signed={signed} />
        </div>
      </div>
      <div>
        <div className="flex flex-col justify-center py-14 md:min-h-[88dvh]">
          <h1 className="text-[clamp(2.9rem,6.2vw,5.4rem)] leading-[1.02] tracking-[-0.03em]">Nothing risky moves until you sign.</h1>
          <p className="mt-7 max-w-[34rem] text-xl leading-relaxed">
            Countersign is a team of AI agents that handles supplier invoices. Routine ones are paid. Anything risky waits for a person.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
            <Link href="/desk" className="button button-main">Try it with 12 invoices</Link>
            <span className="text-faded">or scroll to follow one</span>
          </div>
          <div className="mt-12 md:hidden"><Sheet mark={() => "mark"} stop={false} last={false} signed={false} /></div>
        </div>
        {CHAPTERS.map((item, n) => (
          <section key={item.title} data-n={n} ref={(element) => { chapters.current[n] = element; }} className="py-10 md:flex md:min-h-[72dvh] md:flex-col md:justify-center md:py-0">
            <h2 className="text-3xl md:text-4xl">{item.title}</h2>
            <p className="mt-4 max-w-[31rem]">{item.text}</p>
            {n === CHAPTERS.length - 1 && (
              <div className="mt-8 max-w-[31rem] md:mt-6">
                <div className="md:hidden"><Signature signed={signed} label={signed ? "Signed. Paid to the account on file" : "Waiting for a signature"} /></div>
                <button className="button mt-4 border-sign bg-sign text-white hover:!bg-[#2a2090]" disabled={signed} onClick={() => setSigned(true)}>Sign it</button>
                <p className="mt-3 text-sm text-faded" aria-live="polite">
                  {signed ? "The money goes to the account already on file, never to the one printed on the invoice." : "At the real desk you would also type how you checked it."}
                </p>
              </div>
            )}
          </section>
        ))}
        <div className="h-[6dvh] md:h-[14dvh]" />
      </div>
    </div>
  );
}

function Sheet({ mark, note, stop, last, signed }: { mark: (name: string) => string; note?: string; stop: boolean; last: boolean; signed: boolean }) {
  const lines = [["Corrugated box, medium", "35", "11,340.00"], ["LED tube light, 18W", "39", "11,349.00"], ["A4 paper, box of 5 reams", "34", "11,322.00"]];
  return (
    <div className="w-full max-w-[36rem]" aria-hidden="true">
      <div className="border border-rule bg-sheet px-5 py-6 text-[0.95rem] sm:px-9 sm:py-9 leading-normal">
        <div className="flex items-baseline justify-between">
          <span className="text-2xl font-[620]">Harbour Water Systems</span><span className="text-lg">Invoice</span>
        </div>
        <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
          <dt className="text-faded">Number</dt><dd><span className={`figures ${mark("number")}`}>HWS-2678</span></dd>
          <dt className="text-faded">Order</dt><dd><span className={`figures ${mark("order")}`}>PO-4078</span></dd>
        </dl>
        <div className={`mt-7 ${mark("lines")}`}>
          {lines.map(([item, quantity, amount]) => (
            <div key={item} className="grid grid-cols-[1fr_2.5rem_6rem] sm:grid-cols-[1fr_3rem_7rem] border-t border-rule py-2">
              <span>{item}</span><span className="figures text-right">{quantity}</span><span className="figures text-right">{amount}</span>
            </div>
          ))}
        </div>
        <div className="flex justify-between border-t border-ink pt-3 font-[560]"><span>Total with tax</span><span className={`figures ${mark("total")}`}>₹40,132.98</span></div>
        <div className="mt-6"><span className="text-faded">Pay to account</span><br /><span className={`figures ${mark("account")}`}>DEMO476156329640</span></div>
        <div className={`mt-6 transition-opacity max-md:hidden duration-500 ${last ? "opacity-100" : "opacity-0"}`}><Signature signed={signed} label="Countersigned by" /></div>
      </div>
      <p className={`mt-3 min-h-7 text-lg max-md:hidden ${stop ? "text-stop" : ""}`}>{note}</p>
    </div>
  );
}
