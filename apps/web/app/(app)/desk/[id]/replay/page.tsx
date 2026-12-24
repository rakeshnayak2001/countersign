"use client";

import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Pause, Play, SkipBack, SkipForward } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Document } from "@/components/document";
import { ICONS, Team } from "@/components/team";
import { Problem } from "@/components/ui";
import { call, type CaseDetail, type Event } from "@/lib/api";
import { describe } from "@/lib/story";

const TOOLS: Record<string, string> = { vendor_history: "vendor history", search_invoices: "earlier invoices", read_order: "the order" };

export default function Replay() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<CaseDetail | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([call<CaseDetail>(`/cases/${id}`), call<Event[]>(`/cases/${id}/events`)])
      .then(([detail, history]) => { setData(detail); setEvents(history); })
      .catch((error: Error) => setProblem(error.message));
  }, [id]);

  const end = events.length - 1;
  useEffect(() => {
    if (!playing) return;
    if (step >= end) return setPlaying(false);
    const timer = setTimeout(() => setStep(step + 1), 1800);
    return () => clearTimeout(timer);
  }, [playing, step, end]);

  const event = events[step];
  if (!data || !event) {
    return (
      <div className="mx-auto max-w-[84rem]">
        {problem ? <Problem>{problem}</Problem> : data ? <p>Nothing has happened to this invoice yet. <Link className="link" href={`/desk/${id}`}>Open it</Link> to start.</p> : <p className="text-soft">Fetching the record…</p>}
      </div>
    );
  }
  const moment = describe(event);
  const Icon = ICONS[moment.who] ?? ICONS.Countersign!;
  // The document is shown as it was at this step, so the stamp waits for the end.
  const then = step === end ? data : { ...data, status: "working" as const };
  const d = event.data;
  const facts: [string, string][] = [
    ["When", new Date(event.at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "medium" })],
    ...(d.question ? [["Question", d.question] as [string, string]] : []),
    ...(d.tools_used?.length ? [["Looked at", d.tools_used.map((t: string) => TOOLS[t] ?? t).join(", ")] as [string, string]] : []),
    ...(d.evidence?.length ? [["Evidence", d.evidence.join(", ").replaceAll(":", " ")] as [string, string]] : []),
    ...(d.models?.length ? [["AI model", d.models.map((m: string) => (m === "fake" ? "scripted" : m)).join(", ")] as [string, string]] : []),
    ...(d.cost_usd ? [["Cost", `$${d.cost_usd}`] as [string, string]] : []),
    ...(d.risk ? [["Risk", d.risk.toLowerCase()] as [string, string]] : []),
    ...(d.rules?.length ? [["Rules that applied", d.rules.join(", ").replaceAll("_", " ")] as [string, string]] : []),
    ...(d.policy_version ? [["Policy version", d.policy_version] as [string, string]] : []),
  ];

  return (
    <div className="mx-auto max-w-[84rem]">
      <title>{`Replay | Countersign`}</title>
      <Link href={`/desk/${id}`} className="inline-flex min-h-11 items-center gap-2 rounded font-[600] text-soft hover:text-ink"><ArrowLeft className="size-4" aria-hidden="true" />Back to the invoice</Link>
      <h1 className="mt-2 text-3xl md:text-4xl">Replay: {data.vendor ?? `invoice ${id}`}</h1>
      <p className="mt-2 text-soft">Read from the audit log, which the database does not allow anyone to edit.</p>

      <div className="panel mt-6 flex flex-wrap items-center gap-2 p-3">
        <button className="btn btn-main min-w-28" onClick={() => { if (step >= end) setStep(0); setPlaying(!playing); }}>{playing ? <Pause className="size-4" aria-hidden="true" /> : <Play className="size-4" aria-hidden="true" />}{playing ? "Pause" : "Play"}</button>
        <button className="btn btn-quiet" disabled={step === 0} onClick={() => { setPlaying(false); setStep(step - 1); }}><SkipBack className="size-4" aria-hidden="true" />Back</button>
        <button className="btn btn-quiet" disabled={step === end} onClick={() => { setPlaying(false); setStep(step + 1); }}>Next<SkipForward className="size-4" aria-hidden="true" /></button>
        <label className="flex min-w-48 flex-1 items-center gap-4 px-2">
          <span className="sr-only">Step</span>
          <input type="range" min={0} max={end} value={step} aria-valuetext={`Step ${step + 1}: ${moment.who}`} className="h-6 w-full" onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} />
          <span className="whitespace-nowrap font-[600]">{step + 1} of {events.length}</span>
        </label>
      </div>
      <div className="mt-4"><Team events={events.slice(0, step + 1)} working={false} unseen={step === end ? "Not needed" : "Not yet"} /></div>

      <div className="mt-6 grid items-start gap-6 lg:grid-cols-2">
        <section aria-live="polite" className="panel overflow-hidden p-5 md:p-7 lg:sticky lg:top-6 lg:order-2">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={event.id} initial={{ opacity: 0, x: 28 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -14, transition: { duration: 0.12 } }} transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}>
              <div className="flex items-center gap-3">
                <span aria-hidden="true" className={`grid size-12 shrink-0 place-items-center rounded-full ${moment.alert ? "bg-stop-wash text-stop" : "bg-brand-wash text-brand-deep"}`}><Icon className="size-6" /></span>
                <h2 className="text-3xl">{moment.who}</h2>
              </div>
              <p className={`mt-4 text-xl leading-snug ${moment.alert ? "text-stop" : ""}`}>{moment.text}</p>
              {moment.details.length > 0 && <ul className="mt-3 list-disc space-y-1 pl-5">{moment.details.map((line, n) => <li key={n}>{line}</li>)}</ul>}
              <dl className="mt-6">
                {facts.map(([name, value]) => (
                  <div key={name} className="grid gap-x-4 border-t border-line py-2.5 sm:grid-cols-[10rem_1fr]"><dt className="text-soft">{name}</dt><dd className="break-words font-[540]">{value}</dd></div>
                ))}
              </dl>
              <details className="mt-2">
                <summary className="link w-fit cursor-pointer py-2">The full record</summary>
                <pre className="mt-2 max-h-96 overflow-auto rounded-xl bg-canvas p-4 text-sm" tabIndex={0}>{JSON.stringify(event, null, 2)}</pre>
              </details>
            </motion.div>
          </AnimatePresence>
        </section>
        <div className="lg:order-1"><Document data={then} fields={moment.fields} /></div>
      </div>
    </div>
  );
}
