"use client";

import { AnimatePresence, motion } from "motion/react";
import { useState } from "react";
import { API, type CaseDetail } from "@/lib/api";

/** The original invoice, with the values being talked about marked on it. */
export function Document({ data, fields, reading = false }: { data: CaseDetail; fields: string[]; reading?: boolean }) {
  const [failed, setFailed] = useState(false);
  const shown = Object.entries(data.places).filter(([name]) =>
    fields.some((field) => name === field || name.startsWith(`${field}.`)),
  );
  const noPlaces = fields.length > 0 && data.reading?.method === "read_twice";
  const stamp = data.status === "done" ? "Paid" : data.status === "rejected" ? "Rejected" : null;
  return (
    <figure>
      <div className="relative overflow-hidden rounded-xl bg-white shadow-panel ring-1 ring-line">
        {failed ? (
          <p className="p-8 text-soft">The document could not be loaded. Refresh the page to try again.</p>
        ) : (
          // The API makes this image, so Next's image service would add nothing.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`${API}/cases/${data.id}/page.png`} width={1191} height={1684} className="block h-auto w-full"
            alt={data.invoice ? `Invoice ${data.invoice.invoice_number} from ${data.invoice.vendor_name}` : "The original invoice, not read yet"}
            onError={() => setFailed(true)}
          />
        )}
        <AnimatePresence>
          {shown.map(([name, [x, y, w, h]], n) => (
            <motion.span
              key={name} aria-hidden="true" data-mark={name}
              initial={{ opacity: 0, scaleX: 0 }} animate={{ opacity: 1, scaleX: 1 }} exit={{ opacity: 0 }}
              transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1], delay: Math.min(n, 6) * 0.06 }}
              className="absolute origin-left rounded-[4px] bg-brand/18 mix-blend-multiply ring-2 ring-brand"
              style={{ left: `${x * 100 - 0.7}%`, top: `${y * 100 - 0.4}%`, width: `${w * 100 + 1.4}%`, height: `${h * 100 + 0.8}%` }}
            />
          ))}
        </AnimatePresence>
        {reading && <div className="scan" />}
        <AnimatePresence initial={false}>
          {stamp && (
            <motion.p
              aria-hidden="true" initial={{ scale: 2.2, opacity: 0, rotate: -24 }} animate={{ scale: 1, opacity: 1, rotate: -10 }} exit={{ opacity: 0 }}
              transition={{ type: "spring", duration: 0.5, bounce: 0.3 }}
              className={`absolute bottom-[9%] right-[8%] rounded-xl border-4 bg-white/85 px-5 py-1 text-4xl font-[800] tracking-[-0.03em] ${stamp === "Paid" ? "border-ok text-ok" : "border-stop text-stop"}`}
            >{stamp}</motion.p>
          )}
        </AnimatePresence>
      </div>
      {noPlaces && <figcaption className="mt-3 text-sm text-soft">This is a scan with no text inside, so values cannot be marked on it.</figcaption>}
    </figure>
  );
}
