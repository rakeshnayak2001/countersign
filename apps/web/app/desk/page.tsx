"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Problem } from "@/components/frame";
import { call, money, start, type CaseRow } from "@/lib/api";

const GROUPS: { title: string; empty: string; has: CaseRow["status"][] }[] = [
  { title: "Needs you", empty: "Nothing is waiting for a decision.", has: ["needs_you"] },
  { title: "In progress", empty: "Nothing is in progress.", has: ["working", "with_vendor"] },
  { title: "Not started", empty: "Every invoice has been started.", has: ["new"] },
  { title: "Done", empty: "Nothing is finished yet.", has: ["done", "rejected"] },
];

const STATE: Record<CaseRow["status"], string> = {
  new: "Not started", working: "Agents are working", needs_you: "Waiting for you",
  with_vendor: "Asked the vendor", done: "Paid", rejected: "Rejected",
};

export default function Desk() {
  const [rows, setRows] = useState<CaseRow[] | null>(null);
  const [scripted, setScripted] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  const load = useCallback(async () => {
    try {
      setRows(await call<CaseRow[]>("/cases"));
      setProblem(null);
    } catch (error) {
      setProblem((error as Error).message);
    }
  }, []);

  useEffect(() => {
    void load();
    call<{ model: string }>("/meta").then((meta) => setScripted(meta.model === "scripted")).catch(() => {});
    const timer = setInterval(() => { if (!document.hidden) void load(); }, 3000);
    return () => clearInterval(timer);
  }, [load]);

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

  const fresh = rows?.filter((row) => row.status === "new") ?? [];
  const next = fresh.slice(0, 3);

  return (
    <div className="mx-auto max-w-[84rem] px-5 py-10 md:px-8">
      <title>The desk | Countersign</title>
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <h1 className="text-5xl">The desk</h1>
          <p className="mt-3 max-w-[38rem]">Open an invoice and hand it to the agents, or start the next three together.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="button button-main" disabled={starting || next.length === 0} onClick={() => act(async () => { for (const row of next) await start(`/cases/${row.id}/run`); })}>
            {next.length ? `Start the next ${next.length === 1 ? "one" : next.length}` : "All started"}
          </button>
          <button className="button" disabled={starting} onClick={() => act(() => call("/reset", {}))}>Reset the desk</button>
        </div>
      </div>
      {scripted && <Scripted />}
      {problem && <div className="mt-6"><Problem>{problem}</Problem></div>}
      {!rows && !problem && <p className="mt-10 text-faded">Fetching the invoices…</p>}
      {rows && GROUPS.map((group) => {
        const mine = rows.filter((row) => group.has.includes(row.status));
        return (
          <section key={group.title} className="mt-10">
            <h2 className="flex items-baseline gap-3 text-2xl">{group.title}<span className="figures text-base text-faded">{mine.length}</span></h2>
            {mine.length === 0 ? <p className="mt-2 border-t border-rule pt-3 text-faded">{group.empty}</p> : (
              <ul className="mt-2 border-t border-rule">
                {mine.map((row) => (
                  <li key={row.id} className="border-b border-rule">
                    <Link href={`/desk/${row.id}`} className="grid items-baseline gap-x-6 gap-y-0.5 px-1 py-3 hover:bg-sheet sm:grid-cols-[1.3fr_1.2fr_1fr_auto]">
                      <span className="font-[560]">{row.vendor ?? `Unread invoice ${row.id}`}</span>
                      <span className="text-faded">{row.about}</span>
                      <span className={row.risk === "CRITICAL" ? "text-stop" : ""}>{row.risk === "CRITICAL" ? "Critical: needs checking" : row.status === "needs_you" && row.handed_over ? "Passed to you" : STATE[row.status]}</span>
                      <span className="figures sm:min-w-32 sm:text-right">{row.total === null ? "" : money(row.total)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}
    </div>
  );
}

function Scripted() {
  return (
    <p className="mt-6 border-l-4 border-ink bg-sheet px-4 py-3">
      <strong className="font-[620]">The AI on this demo is scripted.</strong> It already knows these sample invoices, so it shows how Countersign works and not how accurate a real model is. The matching, rules, approvals and payments are the real code. Everyone shares this desk.
    </p>
  );
}
