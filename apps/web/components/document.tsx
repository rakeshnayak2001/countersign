"use client";

import { useState } from "react";
import { API, type CaseDetail } from "@/lib/api";

/** The original invoice, with the values being talked about marked on it. */
export function Document({ data, fields }: { data: CaseDetail; fields: string[] }) {
  const [failed, setFailed] = useState(false);
  const shown = Object.entries(data.places).filter(([name]) =>
    fields.some((field) => name === field || name.startsWith(`${field}.`)),
  );
  const noPlaces = fields.length > 0 && data.reading?.method === "read_twice";
  return (
    <figure>
      <div className="relative border border-rule bg-sheet">
        {failed ? (
          <p className="p-8 text-faded">The document could not be loaded. Refresh the page to try again.</p>
        ) : (
          // The API makes this image, so Next's image service would add nothing.
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={`${API}/cases/${data.id}/page.png`} width={1191} height={1684} className="block h-auto w-full"
            alt={data.invoice ? `Invoice ${data.invoice.invoice_number} from ${data.invoice.vendor_name}` : "The original invoice, not read yet"}
            onError={() => setFailed(true)}
          />
        )}
        {shown.map(([name, [x, y, w, h]]) => (
          <span
            key={name} aria-hidden="true" data-mark={name}
            className="absolute border-2 border-ink mix-blend-multiply bg-[#cfdccf]/60"
            style={{ left: `${x * 100 - 0.7}%`, top: `${y * 100 - 0.4}%`, width: `${w * 100 + 1.4}%`, height: `${h * 100 + 0.8}%` }}
          />
        ))}
      </div>
      {noPlaces && (
        <figcaption className="mt-2 text-sm text-faded">This is a scan with no text inside, so values cannot be marked on it.</figcaption>
      )}
    </figure>
  );
}
