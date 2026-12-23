"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Document } from "@/components/document";
import { Problem } from "@/components/frame";
import { Team } from "@/components/team";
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
      <div className="mx-auto max-w-[84rem] px-5 py-12 md:px-8">
        {problem ? <Problem>{problem}</Problem> : data ? <p>Nothing has happened to this invoice yet. <Link className="link" href={`/desk/${id}`}>Open it</Link> to start.</p> : <p className="text-faded">Fetching the record…</p>}
      </div>
    );
  }
  const moment = describe(event);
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
    <div className="mx-auto max-w-[84rem] px-5 py-8 md:px-8">
      <title>{`Replay | Countersign`}</title>
      <Link href={`/desk/${id}`} className="link">Back to the invoice</Link>
      <h1 className="mt-4 text-4xl">Replay: {data.vendor ?? `invoice ${id}`}</h1>
      <p className="mt-2 text-faded">Read from the audit log, which the database does not allow anyone to edit.</p>
      <div className="mt-6"><Team events={events.slice(0, step + 1)} working={false} unseen={step === end ? "Not needed" : "Not yet"} /></div>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <button className="button button-main min-w-24 justify-center" onClick={() => { if (step >= end) setStep(0); setPlaying(!playing); }}>{playing ? "Pause" : "Play"}</button>
        <button className="button" disabled={step === 0} onClick={() => { setPlaying(false); setStep(step - 1); }}>Back</button>
        <button className="button" disabled={step === end} onClick={() => { setPlaying(false); setStep(step + 1); }}>Next</button>
        <label className="flex min-w-48 flex-1 items-center gap-3">
          <span className="sr-only">Step</span>
          <input type="range" min={0} max={end} value={step} aria-valuetext={`Step ${step + 1}: ${moment.who}`} className="!border-0 !bg-transparent !p-0 accent-ink" onChange={(e) => { setPlaying(false); setStep(Number(e.target.value)); }} />
          <span className="figures whitespace-nowrap">{step + 1} of {events.length}</span>
        </label>
      </div>

      <div className="mt-8 grid gap-x-12 gap-y-8 lg:grid-cols-2">
        <section aria-live="polite" className="lg:order-2">
          <h2 className="text-3xl">{moment.who}</h2>
          <p className={`mt-3 text-xl ${moment.alert ? "text-stop" : ""}`}>{moment.text}</p>
          {moment.details.length > 0 && <ul className="mt-3 list-disc space-y-1 pl-5">{moment.details.map((line, n) => <li key={n}>{line}</li>)}</ul>}
          <dl className="mt-6 border-t border-rule">
            {facts.map(([name, value]) => (
              <div key={name} className="grid gap-x-4 border-b border-rule py-2 sm:grid-cols-[10rem_1fr]"><dt className="text-faded">{name}</dt><dd className="break-words">{value}</dd></div>
            ))}
          </dl>
          <details className="mt-4">
            <summary className="link cursor-pointer py-1">The full record</summary>
            <pre className="figures mt-2 max-h-96 overflow-auto border border-rule bg-sheet p-4 text-sm" tabIndex={0}>{JSON.stringify(event, null, 2)}</pre>
          </details>
        </section>
        <div className="lg:order-1"><Document data={data} fields={moment.fields} /></div>
      </div>
    </div>
  );
}
