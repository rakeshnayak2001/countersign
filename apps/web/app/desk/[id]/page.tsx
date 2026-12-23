"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Approval } from "@/components/approval";
import { Document } from "@/components/document";
import { Problem } from "@/components/frame";
import { Team } from "@/components/team";
import { API, call, money, start, type CaseDetail, type Event } from "@/lib/api";
import { describe } from "@/lib/story";

export default function CasePage() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<CaseDetail | null>(null);
  const [events, setEvents] = useState<Event[]>([]);
  const [fields, setFields] = useState<string[]>([]);
  const [picked, setPicked] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [detail, history] = await Promise.all([call<CaseDetail>(`/cases/${id}`), call<Event[]>(`/cases/${id}/events`)]);
      setData(detail);
      setEvents(history);
      setProblem(null);
    } catch (error) {
      setProblem((error as Error).message);
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  const working = data?.status === "working";
  useEffect(() => {
    if (!working) return;
    const source = new EventSource(`${API}/cases/${id}/live`);
    source.onmessage = (message) => {
      const event: Event = JSON.parse(message.data);
      setEvents((old) => (old.some((e) => e.id === event.id) ? old : [...old, event]));
    };
    source.addEventListener("settled", () => { source.close(); void load(); });
    return () => source.close();
  }, [working, id, load]);

  async function handOver() {
    try {
      await start(`/cases/${id}/run`);
      setFields([]);
      setPicked(null);
      await load();
    } catch (error) {
      setProblem((error as Error).message);
    }
  }

  if (!data) {
    return <div className="mx-auto max-w-[84rem] px-5 py-12 md:px-8">{problem ? <Problem>{problem}</Problem> : <p className="text-faded">Fetching the invoice…</p>}</div>;
  }

  const pick = (event: Event) => {
    const same = picked === event.id;
    setPicked(same ? null : event.id);
    setFields(same ? [] : describe(event).fields);
  };

  return (
    <div className="mx-auto max-w-[84rem] px-5 py-8 md:px-8">
      <title>{`${data.vendor ?? "Invoice"} | Countersign`}</title>
      <Link href="/desk" className="link">Back to the desk</Link>
      <div className="mt-4 flex flex-wrap items-baseline justify-between gap-x-8 gap-y-2">
        <h1 className="text-4xl">{data.vendor ?? `Unread invoice ${data.id}`}</h1>
        {data.total !== null && <p className="figures text-2xl">{money(data.total)}</p>}
      </div>
      <p className="mt-1 text-faded">{data.about}</p>
      <div className="mt-6"><Team events={events} working={working} unseen={data.status === "new" ? "Not started" : "Not needed"} /></div>
      {problem && <div className="mt-5"><Problem>{problem}</Problem></div>}

      <div className="mt-8 grid gap-x-12 gap-y-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="lg:order-2">
          <div aria-live="polite"><Outcome data={data} working={working} onStart={handOver} /></div>
          {data.approval && !working && <Approval key={data.approval.id} data={data} onDecided={load} />}
          {events.length > 0 && (
            <section className="mt-8">
              <div className="flex items-baseline justify-between gap-4">
                <h2 className="text-2xl">What happened</h2>
                {!working && <Link href={`/desk/${id}/replay`} className="link">Replay it step by step</Link>}
              </div>
              <ol className="mt-3 border-t border-rule">
                {events.map((event) => {
                  const moment = describe(event);
                  const inside = (
                    <>
                      <span className="font-[560]">{moment.who}</span>
                      <span>
                        <span className={moment.alert ? "text-stop" : ""}>{moment.text}</span>
                        {moment.details.length > 0 && <span className="mt-1 block text-faded">{moment.details.map((line, n) => <span key={n} className="block">{line}</span>)}</span>}
                      </span>
                    </>
                  );
                  const style = "grid w-full gap-x-4 px-2 py-3 text-left sm:grid-cols-[7.5rem_1fr]";
                  return (
                    <li key={event.id} className="border-b border-rule">
                      {moment.fields.length
                        ? <button className={`${style} hover:bg-sheet ${picked === event.id ? "bg-sheet" : ""}`} aria-pressed={picked === event.id} onClick={() => pick(event)}>{inside}</button>
                        : <div className={style}>{inside}</div>}
                    </li>
                  );
                })}
              </ol>
              <p className="mt-2 text-sm text-faded">Select a step to mark the values it is about on the invoice.</p>
            </section>
          )}
        </div>
        <div className="lg:order-1"><div className="lg:sticky lg:top-6"><Document data={data} fields={fields} /></div></div>
      </div>
    </div>
  );
}

function Outcome({ data, working, onStart }: { data: CaseDetail; working: boolean; onStart: () => void }) {
  const box = "border border-rule bg-sheet p-5";
  if (working) return <p className={box}>The agents are working. Each step appears below as it happens.</p>;
  if (data.status === "new") {
    return (
      <div className={box}>
        <p>Nobody has looked at this invoice yet.</p>
        <button className="button button-main mt-4" onClick={onStart}>Hand it to the agents</button>
      </div>
    );
  }
  if (data.status === "done" && data.payment) return <p className={box}>Paid. {money(data.payment.amount)} was scheduled to <span className="figures">{data.payment.account}</span> in the mock ledger.</p>;
  if (data.status === "with_vendor" && data.email) return <p className={box}>A question was written to <span className="break-all">{data.email.to}</span>. Emails here go to a demo outbox and are never sent.</p>;
  if (data.status === "rejected") return <p className={box}>Rejected. Nothing was paid.</p>;
  if (data.status === "needs_you" && !data.approval) {
    return (
      <div className={box}>
        <p>The agents could not finish this one. {data.handed_over}</p>
        <button className="button button-main mt-4" onClick={onStart}>Try again</button>
      </div>
    );
  }
  return null;
}
