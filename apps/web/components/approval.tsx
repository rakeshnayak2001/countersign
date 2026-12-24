"use client";

import { TriangleAlert } from "lucide-react";
import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { money, start, type CaseDetail } from "@/lib/api";
import { motion } from "motion/react";
import { Problem } from "./ui";
import { Signature } from "./signature";

const ADVICE = {
  approve: "The agents suggest approving this.",
  check: "The agents suggest checking this carefully before you decide.",
  reject: "The agents suggest rejecting this.",
};

type Panel = "edit" | "reject" | "ask" | null;

export function Approval({ data, onDecided }: { data: CaseDetail; onDecided: () => void }) {
  const approval = data.approval!;
  const { action } = approval;
  const critical = approval.risk === "CRITICAL";
  const paying = action.type === "schedule_payment";

  const [panel, setPanel] = useState<Panel>(null);
  const [reason, setReason] = useState("");
  const [verified, setVerified] = useState(false);
  const [amount, setAmount] = useState(((action.amount ?? 0) / 100).toFixed(2));
  const [subject, setSubject] = useState(action.subject ?? "");
  const [body, setBody] = useState(action.body ?? "");
  const [text, setText] = useState("");
  const [signed, setSigned] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const sign = useRef<HTMLButtonElement>(null);

  const paise = /^\d+(\.\d{1,2})?$/.test(amount.trim()) ? Math.round(Number(amount) * 100) : 0;
  const changes = paying
    ? paise !== action.amount ? { amount: paise } : {}
    : { ...(subject !== action.subject && { subject }), ...(body !== action.body && { body }) };
  const edited = Object.keys(changes).length > 0;
  const missing = paying && paise <= 0 ? "Enter an amount, such as 40132.98."
    : !paying && !(subject.trim() && body.trim()) ? "The email needs a subject and a message."
    : critical && !reason.trim() ? "Type how you checked this."
    : critical && !verified ? "Tick the box to confirm you checked."
    : null;

  async function send(path: string, given: object) {
    setBusy(true);
    setProblem(null);
    try {
      await start(`/approvals/${approval.id}/${path}`, given);
      onDecided();
    } catch (error) {
      setProblem((error as Error).message);
      setSigned(false);
      setBusy(false);
    }
  }

  async function approve(event: FormEvent) {
    event.preventDefault();
    if (missing) return setProblem(missing);
    setSigned(true);
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    await new Promise((done) => setTimeout(done, still ? 0 : 1000));
    await send("approve", { reason, verified, ...changes });
  }

  // Letters only work while focus is inside this card and not in a text box.
  function shortcut(event: KeyboardEvent) {
    const target = event.target as HTMLElement;
    if (event.ctrlKey || event.metaKey || event.altKey || /INPUT|TEXTAREA/.test(target.tagName)) return;
    const next = { e: "edit", r: "reject", q: "ask" }[event.key.toLowerCase()] as Panel | undefined;
    if (next) { event.preventDefault(); setPanel(panel === next ? null : next); }
    if (event.key.toLowerCase() === "s") { event.preventDefault(); sign.current?.focus(); }
  }

  const toggle = (name: Exclude<Panel, null>, label: string) => (
    <button type="button" className="btn btn-quiet" aria-expanded={panel === name} onClick={() => setPanel(panel === name ? null : name)}>
      {label}
    </button>
  );

  return (
    <motion.section initial={{ opacity: 0, y: 28, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} aria-labelledby="decide" onKeyDown={shortcut} className="panel p-5 shadow-window md:p-7">
      <h2 id="decide" className="text-3xl">
        {paying ? <>Pay {money(action.amount!)}?</> : "Send this email to the vendor?"}
      </h2>
      {paying && <p className="mt-2">To <span className="font-[620]">{action.pay_to_account}</span>, the account on file.</p>}

      <div className={`mt-5 rounded-xl p-4 ${critical ? "bg-stop-wash text-stop" : "bg-hold-wash text-hold"}`}>
        <h3 className="flex items-center gap-2 text-base tracking-normal"><TriangleAlert className="size-5" aria-hidden="true" />Why it stopped</h3>
        <ul className="mt-1.5 space-y-1 font-[540]">{approval.why.map((why) => <li key={why}>{why}</li>)}</ul>
      </div>
      {data.recommendation && <p className="mt-4 font-[600]">{ADVICE[data.recommendation]}</p>}

      {!paying && panel !== "edit" && (
        <blockquote className="mt-5 rounded-xl bg-canvas p-4">
          <p className="font-[560]">{subject}</p>
          <p className="mt-2 whitespace-pre-line">{body}</p>
        </blockquote>
      )}

      <form onSubmit={approve} className="mt-5" noValidate>
        {panel === "edit" && (
          <div className="mb-5 space-y-4 border-t border-line pt-4">
            {paying ? (
              <label className="block">Amount in rupees
                <input inputMode="decimal" className="mt-1" value={amount} onChange={(e) => setAmount(e.target.value)} />
              </label>
            ) : (
              <>
                <label className="block">Subject<input className="mt-1" value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} /></label>
                <label className="block">Message<textarea className="mt-1" rows={9} value={body} maxLength={5000} onChange={(e) => setBody(e.target.value)} /></label>
              </>
            )}
            <p className="text-sm text-soft">A changed action goes through the policy again before it runs.</p>
          </div>
        )}

        {critical && (
          <div className="mb-5 space-y-3 border-t border-line pt-4">
            <label className="block">How did you check this?
              <input className="mt-1" value={reason} maxLength={500} placeholder="For example: called the vendor on the number we already had" onChange={(e) => setReason(e.target.value)} />
            </label>
            <label className="flex items-start gap-3">
              <input type="checkbox" className="mt-0.5 size-5 shrink-0" checked={verified} onChange={(e) => setVerified(e.target.checked)} />
              I checked the details myself, outside this invoice.
            </label>
          </div>
        )}

        <Signature signed={signed} label={signed ? "Signed" : edited ? "Sign to approve your changed version" : "Sign to approve"} />
        <div className="mt-4 flex flex-wrap gap-2">
          <button ref={sign} disabled={busy || signed} className="btn btn-main">
            {paying ? "Sign and pay" : "Sign and send"}
          </button>
          {toggle("edit", "Edit")}
          {toggle("reject", "Reject")}
          {toggle("ask", "Ask the agents")}
        </div>
      </form>

      {(panel === "reject" || panel === "ask") && (
        <form
          className="mt-4 border-t border-line pt-4"
          onSubmit={(event) => { event.preventDefault(); void send(panel, panel === "ask" ? { question: text } : { reason: text }); }}
        >
          <label className="block">{panel === "ask" ? "Your question" : "Why are you rejecting it?"}
            <input autoFocus className="mt-1" value={text} maxLength={300} placeholder={panel === "ask" ? "For example: have we paid this vendor before?" : ""} onChange={(e) => setText(e.target.value)} />
          </label>
          <button disabled={busy || text.trim().length < 3} className="btn btn-main mt-3">{panel === "ask" ? "Ask" : "Reject"}</button>
        </form>
      )}

      {problem && <div className="mt-4"><Problem>{problem}</Problem></div>}
      <p className="mt-5 text-sm text-soft">
        This request expires on {new Date(approval.expires_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}.
        <span className="hidden md:inline"> Keys while you are in this box: S to go to signing, E to edit, R to reject, Q to ask.</span>
      </p>
    </motion.section>
  );
}
