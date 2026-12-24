import { FileText } from "lucide-react";

export const TONES = {
  plain: "bg-canvas text-soft",
  brand: "bg-brand-wash text-brand-deep",
  ok: "bg-ok-wash text-ok",
  hold: "bg-hold-wash text-hold",
  stop: "bg-stop-wash text-stop",
};
export type Tone = keyof typeof TONES;

export function Pill({ tone, children }: { tone: Tone; children: React.ReactNode }) {
  return <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-sm font-[620] ${TONES[tone]}`}>{children}</span>;
}

const TINTS = ["bg-[#e5e3ff] text-[#332ab5]", "bg-[#d8f1f0] text-[#0c5f5c]", "bg-[#ffe6d6] text-[#8a3d0f]", "bg-[#fbe0ee] text-[#8c1f5b]", "bg-[#dfeafe] text-[#1c4aa3]"];

/** A vendor's initials on its own colour, so the same vendor is easy to spot again. */
export function VendorMark({ name, size = "size-9 text-sm" }: { name: string | null; size?: string }) {
  if (!name) return <span aria-hidden="true" className={`grid shrink-0 place-items-center rounded-[10px] bg-line/70 text-soft ${size}`}><FileText className="size-[45%]" /></span>;
  const tint = TINTS[[...name].reduce((sum, c) => sum + c.charCodeAt(0), 0) % TINTS.length];
  return <span aria-hidden="true" className={`grid shrink-0 place-items-center rounded-[10px] font-[720] ${size} ${tint}`}>{name.split(" ").slice(0, 2).map((w) => w[0]).join("")}</span>;
}

export function Problem({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="rounded-[10px] bg-stop-wash px-4 py-3 font-[560] text-stop">{children}</p>;
}

export function Logo() {
  return (
    <span className="inline-flex items-center gap-2 text-xl font-[760] tracking-[-0.03em]">
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden="true"><rect width="32" height="32" rx="9" fill="var(--color-brand)" /><path d="M7 19c3.4-9 7-11 7-8s-4.600 9-2 9 4.400-7 6.300-6-1.800 6 .9 6 3.500-1.800 5.800-2.600" fill="none" stroke="#fff" strokeWidth="2.600" strokeLinecap="round" /></svg>
      Countersign
    </span>
  );
}
