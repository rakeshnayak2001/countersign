"use client";

import { LayoutGroup, motion } from "motion/react";
import { Play, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Pill, Problem, VendorMark, type Tone } from "@/components/ui";
import { call, money, start, type CaseRow } from "@/lib/api";

const COLUMNS: { title: string; empty: string; has: CaseRow["status"][] }[] = [
  { title: "Not started", empty: "Every invoice has been started.", has: ["new"] },
  { title: "In progress", empty: "Start an invoice and it moves here while the agents check it.", has: ["working", "with_vendor"] },
  { title: "Needs you", empty: "Risky invoices stop here and wait for your signature.", has: ["needs_you"] },
  { title: "Finished", empty: "Paid and rejected invoices end up here.", has: ["done", "rejected"] },
];

function stateOf(row: CaseRow): [Tone, string] | null {
  if (row.status === "working") return ["brand", "Working"];
  if (row.status === "with_vendor") return ["plain", "Asked the vendor"];
  if (row.status === "done") return ["ok", "Paid"];
  if (row.status === "rejected") return ["plain", "Rejected"];
  if (row.status === "needs_you") return row.risk === "CRITICAL" ? ["stop", "Critical risk"] : ["hold", row.handed_over ? "Passed to you" : "Needs a signature"];
  return null;
}

export default function Desk() {
  const [rows, setRows] = useState<CaseRow[] | null>(null);
  const [scripted, setScripted] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [shown, setShown] = useState(0); // the one column a phone shows

  const load = useCallback(async () => {
    try {
      setRows(await call<CaseRow[]>("/cases"));
      setProblem(null);
    } catch (error) {
      setProblem((error as Error).message);
    }
  }, []);

  const busy = rows?.some((row) => row.status === "working") ?? false;
  useEffect(() => {
    void load();
    call<{ model: string }>("/meta").then((meta) => setScripted(meta.model === "scripted")).catch(() => {});
  }, [load]);
  useEffect(() => {
    const timer = setInterval(() => { if (!document.hidden) void load(); }, busy ? 1200 : 3000);
    return () => clearInterval(timer);
  }, [load, busy]);

  async function act(work: () => Promise<unknown>) {
    setStarting(true);
    setProblem(null);
    try {
      await work();
      await load();
    } catch (error) {
      setProblem((error as Error).message);
    }
    setStarting(false);
  }

  const next = (rows?.filter((row) => row.status === "new") ?? []).slice(0, 3);

  return (
    <div className="mx-auto max-w-[96rem]">
      <title>The desk | Countersign</title>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-4xl">The desk</h1>
        <div className="flex flex-wrap gap-2">
          <button className="btn btn-quiet" disabled={starting} onClick={() => act(() => call("/reset", {}))}><RotateCcw className="size-4" aria-hidden="true" />Reset the desk</button>
          <button className="btn btn-main" disabled={starting || next.length === 0} onClick={() => act(async () => { for (const row of next) await start(`/cases/${row.id}/run`); setShown(1); })}>
            <Play className="size-4" aria-hidden="true" />{next.length || !rows ? `Start the next ${next.length === 1 ? "one" : next.length || 3}` : "All started"}
          </button>
        </div>
      </div>
      {scripted && (
        <p className="mt-3 max-w-[34rem] text-[0.95rem] text-soft">
          <strong className="font-[680] text-ink">The AI on this demo is scripted.</strong> It already knows these sample invoices, so it shows how Countersign works, not how accurate a real model is. The matching, rules, approvals and payments are the real code. Everyone shares this desk.
        </p>
      )}
      {problem && <div className="mt-5"><Problem>{problem}</Problem></div>}

      <div className="mt-6 grid grid-cols-4 gap-1 rounded-xl bg-line/70 p-1 lg:hidden" role="group" aria-label="Which invoices to show">
        {COLUMNS.map((column, n) => (
          <button key={column.title} aria-pressed={shown === n} onClick={() => setShown(n)} className={`min-h-14 rounded-lg px-1 text-sm font-[620] leading-tight ${shown === n ? "bg-white text-brand-deep" : "text-soft"}`}>
            {column.title}<span className="block">{rows?.filter((row) => column.has.includes(row.status)).length ?? ""}</span>
          </button>
        ))}
      </div>

      <LayoutGroup>
        <div className="mt-4 grid items-start gap-4 lg:mt-6 lg:grid-cols-4">
          {COLUMNS.map((column, n) => {
            const mine = rows?.filter((row) => column.has.includes(row.status)) ?? [];
            return (
              <section key={column.title} aria-labelledby={`column-${n}`} className={shown === n ? "" : "max-lg:hidden"}>
                <h2 id={`column-${n}`} className="mb-3 flex items-center gap-2 text-lg tracking-[-0.01em] max-lg:sr-only">
                  {column.title}
                  {rows && <motion.span key={mine.length} initial={{ scale: 1.4 }} animate={{ scale: 1 }} className={`grid h-6 min-w-6 place-items-center rounded-full px-1.5 text-sm ${column.title === "Needs you" && mine.length ? "bg-brand text-white" : "bg-line text-ink"}`}>{mine.length}</motion.span>}
                </h2>
                {!rows && !problem && <ul aria-label="Fetching the invoices">{[0, 1, 2].map((k) => <li key={k} className="mb-3 h-24 animate-pulse rounded-2xl bg-line/60" />)}</ul>}
                {rows && mine.length === 0 && <p className="rounded-2xl border border-dashed border-[#c3c8e2] p-4 text-soft">{column.empty}</p>}
                <ul>
                  {mine.map((row) => <Card key={row.id} row={row} />)}
                </ul>
              </section>
            );
          })}
        </div>
      </LayoutGroup>
    </div>
  );
}

function Card({ row }: { row: CaseRow }) {
  const state = stateOf(row);
  return (
    <motion.li layout layoutId={`case-${row.id}`} initial={false} transition={{ type: "spring", duration: 0.7, bounce: 0.16 }} className="relative mb-3">
      <Link href={`/desk/${row.id}`} className="panel block p-4 transition-shadow hover:shadow-[0_0_0_2px_var(--color-brand)]">
        <span className="flex items-center gap-3">
          <VendorMark name={row.vendor} />
          <span className="min-w-0 flex-1">
            <span className="block break-words font-[660] leading-snug">{row.vendor ?? `Unread invoice ${row.id}`}</span>
            <span className="block text-sm leading-snug text-soft">{row.about}</span>
          </span>
        </span>
        {(state || row.total !== null) && (
          <span className="mt-3 flex flex-wrap items-center justify-between gap-2">
            {state ? <Pill tone={state[0]}>{state[1]}</Pill> : <span />}
            {row.total !== null && <span className="font-[620]">{money(row.total)}</span>}
          </span>
        )}
        {row.status === "working" && <span aria-hidden="true" className="flow mt-3 block h-1 rounded-full" />}
      </Link>
    </motion.li>
  );
}
