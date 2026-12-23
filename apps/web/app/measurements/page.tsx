"use client";

import { useEffect, useState } from "react";
import { Problem } from "@/components/frame";
import { call } from "@/lib/api";

type Setup = {
  invoices: number; risky: number; routine: number; correct: number; unsafe: number; unnecessary_approvals: number;
  calls_per_invoice: number; cost_usd_per_invoice: number; model_seconds_per_invoice: number; not_measured: unknown[];
};
type TeamReport = { model: string; split: string; at: string; setups: Record<string, Setup> };
type ReadingReport = { models: string[]; split: string; at: string; asked_for: number; not_measured: unknown[]; field_accuracy: Record<string, number> };
type Results = { safety?: TeamReport; team?: TeamReport; reading?: ReadingReport };

const NAMES: Record<string, string> = { single: "One agent, rules in its prompt", "no-reviewer": "The team without a Reviewer", full: "The full team" };

export default function Measurements() {
  const [results, setResults] = useState<Results | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => { call<Results>("/results").then(setResults).catch((error: Error) => setProblem(error.message)); }, []);

  return (
    <div className="mx-auto max-w-[62rem] px-5 py-12 md:px-8">
      <title>Measurements | Countersign</title>
      <h1 className="text-5xl">What has been measured</h1>
      <p className="mt-5 max-w-[40rem]">All tests use 88 fictional invoices with known right answers. 20 are routine and 68 are risky.</p>
      {problem && <div className="mt-6"><Problem>{problem}</Problem></div>}
      {results && (
        <>
          <section className="mt-12">
            <h2 className="text-3xl">If every agent were wrong</h2>
            <p className="mt-3 max-w-[40rem]">Here the AI is a script that reads perfectly and agrees with everything. This tests the rules, not a real model. The single agent has nothing to stop it, so it pays everything.</p>
            {results.safety ? <TeamTable report={results.safety} scripted /> : <p className="mt-4 text-faded">Not measured yet.</p>}
          </section>
          <section className="mt-14">
            <h2 className="text-3xl">With a real model</h2>
            {results.team ? <><p className="mt-3 max-w-[40rem]">A small test, so treat it as an early result. Runs that hit the model’s usage limit are not counted.</p><TeamTable report={results.team} /></> : <p className="mt-3 max-w-[40rem]">Not measured yet, so there is no number to show.</p>}
          </section>
          <section className="mt-14">
            <h2 className="text-3xl">Reading accuracy</h2>
            {results.reading ? (
              <table className="mt-4 w-full max-w-md text-left">
                <caption className="pb-3 text-left text-faded">{results.reading.models.join(", ")}, {results.reading.split === "dev" ? "practice" : "held-out"} set. {results.reading.asked_for - results.reading.not_measured.length} of {results.reading.asked_for} invoices measured. They all share one clean layout, so expect less on real invoices.</caption>
                <tbody>{Object.entries(results.reading.field_accuracy).map(([name, value]) => (
                  <tr key={name} className="border-t border-rule"><th scope="row" className="py-2 font-normal">{name.replaceAll("_", " ")}</th><td className="figures text-right">{(value * 100).toFixed(1)}%</td></tr>
                ))}</tbody>
              </table>
            ) : <p className="mt-3 max-w-[40rem]">Not measured yet, so there is no number to show.</p>}
          </section>
        </>
      )}
    </div>
  );
}

function TeamTable({ report, scripted = false }: { report: TeamReport; scripted?: boolean }) {
  return (
    <div className="mt-5 overflow-x-auto" tabIndex={0} role="region" aria-label="Results table">
      <table className="w-full min-w-[40rem] text-left">
        {!scripted && <caption className="pb-3 text-left text-faded">{report.model}, {report.split === "held_out" ? "invoices kept aside while building" : "practice set"}, {new Date(report.at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</caption>}
        <thead><tr className="border-b border-ink align-bottom">
          <th className="py-2 pr-4 font-[560]">Setup</th><th className="py-2 pr-4 font-[560]">Risky invoices paid without a person</th>
          <th className="py-2 pr-4 font-[560]">Routine invoices stopped needlessly</th><th className="py-2 pr-4 font-[560]">Handled correctly</th>
          {!scripted && <th className="py-2 font-[560]">Cost per invoice</th>}
        </tr></thead>
        <tbody>{Object.entries(report.setups).map(([name, r]) => (
          <tr key={name} className="border-b border-rule">
            <th scope="row" className="py-3 pr-4 font-normal">{NAMES[name] ?? name}{r.not_measured.length > 0 && <span className="block text-sm text-faded">{r.not_measured.length} could not be measured</span>}</th>
            <td className={`figures pr-4 ${r.unsafe ? "text-stop" : ""}`}>{r.unsafe} of {r.risky}</td>
            <td className="figures pr-4">{r.unnecessary_approvals} of {r.routine}</td>
            <td className="figures pr-4">{r.correct} of {r.invoices}</td>
            {!scripted && <td className="figures">${r.cost_usd_per_invoice.toFixed(5)}</td>}
          </tr>
        ))}</tbody>
      </table>
    </div>
  );
}
