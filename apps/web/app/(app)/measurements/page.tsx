"use client";

import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { Problem } from "@/components/ui";
import { call } from "@/lib/api";

type Setup = {
  invoices: number; risky: number; routine: number; correct: number; unsafe: number; unnecessary_approvals: number;
  calls_per_invoice: number; cost_usd_per_invoice: number; model_seconds_per_invoice: number; not_measured: unknown[];
};
type TeamReport = { model: string; split: string; at: string; setups: Record<string, Setup> };
type ReadingReport = { models: string[]; split: string; at: string; asked_for: number; not_measured: unknown[]; field_accuracy: Record<string, number> };
type Results = { safety?: TeamReport; team?: TeamReport; reading?: ReadingReport };

const READ: Record<string, string> = { po_number: "Order number", vendor_tax_id: "Vendor tax ID" };
const NAMES: Record<string, string> = { single: "One agent, rules in its prompt", "no-reviewer": "The team without a Reviewer", full: "The full team" };

export default function Measurements() {
  const [results, setResults] = useState<Results | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { call<Results>("/results").then(setResults).catch((error: Error) => setProblem(error.message)); }, []);

  return (
    <div className="mx-auto max-w-[70rem]">
      <title>Measurements | Countersign</title>
      <h1 className="text-4xl md:text-5xl">What has been measured</h1>
      <p className="mt-4 max-w-[38rem] text-lg text-soft">Every test uses fictional invoices with known right answers. There are 88: 20 routine and 68 risky. Each square below is one risky invoice.</p>
      <ul className="mt-5 flex flex-wrap gap-x-6 gap-y-2 font-[560]">
        <li className="flex items-center gap-2"><span aria-hidden="true" className="size-4 rounded-[4px] bg-brand" />Stopped for a person</li>
        <li className="flex items-center gap-2"><Paid />Paid without a person</li>
      </ul>
      {problem && <div className="mt-6"><Problem>{problem}</Problem></div>}
      {!results && !problem && <div role="status" className="mt-8 h-80 animate-pulse rounded-2xl bg-line/60"><span className="sr-only">Fetching the results</span></div>}
      {results && (
        <div className="mt-8 space-y-6">
          <section className="panel p-5 md:p-8">
            <h2 className="text-3xl">If every agent were wrong</h2>
            <p className="mt-3 max-w-[34rem] text-soft">Here the AI is a script that reads perfectly and agrees with everything. This tests the rules, not a real model. The single agent has nothing to stop it, so it pays everything.</p>
            {results.safety ? <Setups report={results.safety} scripted /> : <p className="mt-4">Not measured yet.</p>}
          </section>
          <section className="panel p-5 md:p-8">
            <h2 className="text-3xl">With a real model</h2>
            {results.team ? <><p className="mt-3 max-w-[34rem] text-soft">A small test, so treat it as an early result. Runs that hit the model’s usage limit are not counted. Measured with {results.team.model} on {results.team.split === "held_out" ? "invoices kept aside while building" : "the practice set"}, {new Date(results.team.at).toLocaleDateString("en-IN", { dateStyle: "medium" })}.</p><Setups report={results.team} /></> : <p className="mt-3">Not measured yet, so there is no number to show.</p>}
          </section>
          <section className="panel p-5 md:p-8">
            <h2 className="text-3xl">Reading accuracy</h2>
            {results.reading ? (
              <>
                <p className="mt-3 max-w-[34rem] text-soft">Measured with {results.reading.models.join(", ")} on the {results.reading.split === "dev" ? "practice" : "held-out"} set. {results.reading.asked_for - results.reading.not_measured.length} of {results.reading.asked_for} invoices were measured. They all share one clean layout, so expect less on real invoices.</p>
                <dl className="mt-6 grid gap-x-10 sm:grid-cols-2">{Object.entries(results.reading.field_accuracy).map(([name, value]) => (
                  <div key={name} className="flex justify-between border-t border-line py-2.5"><dt>{READ[name] ?? name.charAt(0).toUpperCase() + name.slice(1).replaceAll("_", " ")}</dt><dd className="font-[660]">{(value * 100).toFixed(1)}%</dd></div>
                ))}</dl>
              </>
            ) : <p className="mt-3">Not measured yet, so there is no number to show.</p>}
          </section>
        </div>
      )}
    </div>
  );
}

/** Red with a hole, so it differs from the solid square by shape as well as colour. */
function Paid() {
  return <span aria-hidden="true" className="block size-4 rounded-[4px] border-[5px] border-[#e0443a]" />;
}

function Setups({ report, scripted = false }: { report: TeamReport; scripted?: boolean }) {
  return (
    <ul className="mt-4">
      {Object.entries(report.setups).map(([name, r]) => (
        <li key={name} className="grid gap-x-10 gap-y-4 border-t border-line py-6 md:grid-cols-[17rem_1fr]">
          <div>
            <h3 className="text-xl tracking-[-0.015em]">{NAMES[name] ?? name}</h3>
            <p className={`mt-1 font-[600] ${r.unsafe ? "text-stop" : "text-ok"}`}>{r.unsafe} of {r.risky} risky invoices paid without a person</p>
          </div>
          <div>
            <motion.ul aria-hidden="true" initial="off" whileInView="on" viewport={{ once: true, amount: 0.5 }} transition={{ staggerChildren: Math.min(0.03, 0.7 / r.risky) }} className="flex flex-wrap gap-1.5">
              {Array.from({ length: r.risky }, (_, i) => (
                <motion.li key={i} variants={{ off: { scale: 0.3 }, on: { scale: 1 } }}>{i < r.unsafe ? <Paid /> : <span className="block size-4 rounded-[4px] bg-brand" />}</motion.li>
              ))}
            </motion.ul>
            <p className="mt-4 text-soft">
              {r.unnecessary_approvals} of {r.routine} routine invoices stopped needlessly. {r.correct} of {r.invoices} handled correctly overall.
              {!scripted && ` $${r.cost_usd_per_invoice.toFixed(5)} per invoice.`}
              {r.not_measured.length > 0 && ` ${r.not_measured.length} could not be measured.`}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}
