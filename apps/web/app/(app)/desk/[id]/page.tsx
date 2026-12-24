"use client";

import { motion } from "motion/react";
import { ArrowLeft, CircleCheck, CircleX, Mail, Play } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Approval } from "@/components/approval";
import { Document } from "@/components/document";
import { ICONS, Team, whoIsNext } from "@/components/team";
import { Problem, VendorMark } from "@/components/ui";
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
    return <div className="mx-auto max-w-[84rem]">{problem ? <Problem>{problem}</Problem> : <div role="status"><span className="sr-only">Fetching the invoice</span><div className="h-14 w-72 max-w-full animate-pulse rounded-xl bg-line/60" /><div className="mt-6 h-32 animate-pulse rounded-2xl bg-line/60" /><div className="mt-6 h-96 animate-pulse rounded-2xl bg-line/60" /></div>}</div>;
  }

  const pick = (event: Event) => {
    const same = picked === event.id;
    setPicked(same ? null : event.id);
    setFields(same ? [] : describe(event).fields);
  };

  // While the agents work, the page marks whatever the latest step was about.
  const latest = events.at(-1);
  const marks = working && picked === null && latest ? describe(latest).fields : fields;

  return (
    <div className="mx-auto max-w-[84rem]">
      <title>{`${data.vendor ?? "Invoice"} | Countersign`}</title>
      <Link href="/desk" className="inline-flex min-h-11 items-center gap-2 rounded font-[600] text-soft hover:text-ink"><ArrowLeft className="size-4" aria-hidden="true" />Back to the desk</Link>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-3">
        <VendorMark name={data.vendor} size="size-14 text-xl" />
        <div className="mr-auto min-w-0">
          <h1 className="text-3xl md:text-4xl">{data.vendor ?? `Unread invoice ${data.id}`}</h1>
          <p className="mt-1 text-soft">{data.about}</p>
        </div>
        {data.total !== null && <p className="text-3xl font-[720] tracking-[-0.03em] md:text-4xl">{money(data.total)}</p>}
      </div>
      <div className="mt-6"><Team events={events} working={working} unseen={data.status === "new" ? "Not started" : "Not needed"} /></div>
      {problem && <div className="mt-5"><Problem>{problem}</Problem></div>}

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="lg:order-2">
          <div aria-live="polite"><Outcome data={data} working={working} onStart={handOver} /></div>
          {data.approval && !working && <Approval key={data.approval.id} data={data} onDecided={load} />}
          {events.length > 0 && (
            <section className="panel mt-6 p-3 md:p-4">
              <div className="flex flex-wrap items-center justify-between gap-x-4 px-2 pt-1">
                <h2 className="text-xl">What happened</h2>
                {!working && <Link href={`/desk/${id}/replay`} className="link py-2">Replay it step by step</Link>}
              </div>
              <ol className="mt-1">
                {events.map((event) => {
                  const moment = describe(event);
                  const Icon = ICONS[moment.who] ?? ICONS.Countersign!;
                  const inside = (
                    <>
                      <span aria-hidden="true" className={`grid size-9 shrink-0 place-items-center rounded-full ${moment.alert ? "bg-stop-wash text-stop" : moment.who === "You" ? "bg-brand text-white" : "bg-brand-wash text-brand-deep"}`}><Icon className="size-[1.15rem]" /></span>
                      <span className="min-w-0">
                        <span className="block font-[660]">{moment.who}</span>
                        <span className={`block ${moment.alert ? "text-stop" : ""}`}>{moment.text}</span>
                        {moment.details.length > 0 && <span className="mt-1 block text-soft">{moment.details.map((line, n) => <span key={n} className="block">{line}</span>)}</span>}
                      </span>
                    </>
                  );
                  const style = "flex w-full gap-3 rounded-xl px-2 py-2.5 text-left";
                  return (
                    <motion.li key={event.id} initial={working ? { opacity: 0, x: 24 } : false} animate={{ opacity: 1, x: 0 }}>
                      {moment.fields.length
                        ? <button className={`${style} hover:bg-canvas ${picked === event.id ? "bg-brand-wash" : ""}`} aria-pressed={picked === event.id} onClick={() => pick(event)}>{inside}</button>
                        : <div className={style}>{inside}</div>}
                    </motion.li>
                  );
                })}
              </ol>
              <p className="px-2 pb-1 pt-2 text-sm text-soft">Select a step to mark its values on the invoice.</p>
            </section>
          )}
        </div>
        <div className="lg:order-1"><div className="lg:sticky lg:top-6"><Document data={data} fields={marks} reading={working && ["Extractor", "Reviewer"].includes(whoIsNext(events))} /></div></div>
      </div>
    </div>
  );
}

function Outcome({ data, working, onStart }: { data: CaseDetail; working: boolean; onStart: () => void }) {
  const box = "panel p-5 md:p-7";
  if (working) return <p className={`${box} text-lg font-[600]`}>The agents are working. Each step appears below as it happens.</p>;
  if (data.status === "new") {
    return (
      <div className={box}>
        <h2 className="text-3xl">Nobody has read this one yet.</h2>
        <p className="mt-3 text-soft">The agents will read it, check it against the order, and look into anything odd. You can watch every step.</p>
        <button className="btn btn-main mt-5" onClick={onStart}><Play className="size-4" aria-hidden="true" />Hand it to the agents</button>
      </div>
    );
  }
  const result = (Icon: typeof Mail, tone: string, title: string, text: React.ReactNode) => (
    <div className={`${box} flex gap-4`}>
      <motion.span initial={{ scale: 0.5 }} animate={{ scale: 1 }} transition={{ type: "spring", duration: 0.5, bounce: 0.35 }} aria-hidden="true" className={`grid size-12 shrink-0 place-items-center rounded-full ${tone}`}><Icon className="size-7" /></motion.span>
      <div className="min-w-0"><h2 className="text-2xl">{title}</h2><p className="mt-1.5 break-words">{text}</p></div>
    </div>
  );
  if (data.status === "done" && data.payment) return result(CircleCheck, "bg-ok-wash text-ok", "Paid.", <>{money(data.payment.amount)} was scheduled to {data.payment.account} in the mock ledger.</>);
  if (data.status === "with_vendor" && data.email) return result(Mail, "bg-brand-wash text-brand-deep", "Waiting for the vendor", <>A question was written to {data.email.to}. Emails here go to a demo outbox and are never sent.</>);
  if (data.status === "rejected") return result(CircleX, "bg-stop-wash text-stop", "Rejected. Nothing was paid.", "The reason you gave is saved in the record.");
  if (data.status === "needs_you" && !data.approval) {
    return (
      <div className={box}>
        <h2 className="text-2xl">The agents could not finish this one.</h2>
        <p className="mt-2">{data.handed_over}</p>
        <button className="btn btn-main mt-5" onClick={onStart}>Try again</button>
      </div>
    );
  }
  return null;
}
