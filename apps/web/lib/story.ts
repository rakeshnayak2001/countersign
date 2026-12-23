import { money, type Event } from "./api";

export const TEAM = ["Extractor", "Matcher", "Planner", "Investigator", "Reviewer", "Policy gate"] as const;
export type Member = (typeof TEAM)[number];

export type Moment = { who: string; member?: Member; text: string; details: string[]; fields: string[]; alert?: boolean; waits?: boolean };

/** Which printed values a kind of issue is about. */
export const FIELDS: Record<string, string[]> = {
  bank: ["bank_account"],
  duplicate: ["invoice_number", "po_number", "total"],
  order: ["po_number", "lines", "total"],
  vendor: ["vendor_name", "vendor_tax_id"],
};

const STEP: Record<string, string> = {
  reread: "Read the document again",
  duplicate: "Look for an earlier copy",
  bank: "Look into the bank account",
  order: "Compare with the order",
  vendor: "Look at the vendor's history",
};

const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

export function actionText(action: Record<string, any>): string {
  if (action.type === "schedule_payment") return `Pay ${money(action.amount)} to the account on file`;
  if (action.type === "email_vendor") return "Email the vendor with a question";
  return "Change the vendor's bank details";
}

/** One saved step, in plain words. */
export function describe({ actor, event, data }: Event): Moment {
  const none: string[] = [];
  switch (event) {
    case "extracted":
      return {
        who: "Extractor", member: "Extractor", fields: ["invoice_number", "total", "bank_account"],
        text: data.verified
          ? data.method === "read_twice"
            ? "Read the scan twice. Both readings agree."
            : "Read the invoice. Every value is printed on the page."
          : "Read the invoice, but could not confirm the reading.",
        details: data.problems.map(sentence), alert: !data.verified,
      };
    case "matched": {
      const problems = [
        ...(data.bank_matches === false ? ["The bank account differs from the one on file"] : none),
        ...data.possible_duplicates.map((n: number) => `Looks like case ${n}`),
        ...data.problems.map(sentence),
      ];
      return {
        who: "Matcher", member: "Matcher", alert: problems.length > 0, details: problems,
        fields: problems.length ? [...(data.bank_matches === false ? FIELDS.bank! : none), ...(data.problems.length ? FIELDS.order! : none), ...(data.possible_duplicates.length ? FIELDS.duplicate! : none)] : ["po_number", "lines"],
        text: problems.length ? "Compared it with our records and found something wrong." : "It matches what we ordered and received.",
      };
    }
    case "planned":
      return {
        who: "Planner", member: "Planner", fields: none,
        text: data.steps.length ? "Decided what to look into." : "Nothing needs looking into.",
        details: data.steps.map((s: { kind: string }) => STEP[s.kind] ?? s.kind),
      };
    case "investigated":
    case "answered":
      return {
        who: "Investigator", member: "Investigator", fields: FIELDS[data.kind] ?? none,
        text: data.summary, details: none, alert: data.conclusion === "problem",
      };
    case "reviewed":
      return {
        who: "Reviewer", member: "Reviewer", fields: ["invoice_number", "total", "bank_account"],
        text: data.agrees ? "Checked the document again and agrees." : "Does not agree with going ahead.",
        details: [data.reason], alert: !data.agrees,
      };
    case "blocked":
      return { who: "Policy gate", member: "Policy gate", fields: none, text: "Stopped the action.", details: data.reason.split("; "), alert: true };
    case "approval_requested":
      return { waits: true, who: "Policy gate", member: "Policy gate", fields: none, text: `Asked a person to decide: ${actionText(data.action).toLowerCase()}.`, details: none };
    case "approved":
      return { who: "You", fields: none, text: "Approved it.", details: data.reason ? [data.reason] : none };
    case "edited_and_approved":
      return { who: "You", fields: none, text: `Changed it and approved: ${actionText(data.action).toLowerCase()}.`, details: data.reason ? [data.reason] : none };
    case "rejected":
      return { who: "You", member: "Policy gate", fields: none, text: "Rejected it.", details: [data.reason] };
    case "asked":
      return { who: "You", fields: none, text: `Asked: ${data.question}`, details: none };
    case "executed":
      return {
        who: "Executor", member: "Policy gate", fields: none, details: none,
        text: data.action.type === "schedule_payment"
          ? `Scheduled ${money(data.action.amount)} in the mock ledger.`
          : data.action.type === "email_vendor" ? "Put the email in the demo outbox. It is never really sent." : "Updated the vendor.",
      };
    case "imported":
      return { who: "Countersign", fields: none, text: "This one was already paid when the demo began.", details: none };
    case "handed_over":
      return { who: "Countersign", fields: none, text: "Passed the case to a person.", details: [data.reason], alert: true };
    default:
      return { who: actor, fields: none, text: event, details: none };
  }
}
