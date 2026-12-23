export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Status = "new" | "working" | "needs_you" | "with_vendor" | "done" | "rejected";
export type Risk = "HIGH" | "CRITICAL";

export type CaseRow = {
  id: number;
  status: Status;
  about: string | null;
  vendor: string | null;
  number: string | null;
  total: number | null;
  risk: Risk | null;
  recommendation: "approve" | "check" | "reject" | null;
  handed_over: string | null;
};

export type Finding = {
  kind: string;
  question: string;
  conclusion: "explained" | "problem" | "unclear";
  summary: string;
  evidence: string[];
};

export type Action = {
  type: "schedule_payment" | "email_vendor" | "update_vendor_bank";
  amount?: number;
  pay_to_account?: string;
  subject?: string;
  body?: string;
};

export type CaseDetail = CaseRow & {
  invoice: { invoice_number: string; vendor_name: string; total: number; bank_account: string } | null;
  summary: { findings?: Finding[]; verdict?: { agrees: boolean; reason: string } | null } | null;
  reading: { verified: boolean; method: string; problems: string[] } | null;
  places: Record<string, [number, number, number, number]>;
  vendor_on_file: { name: string; bank_account: string; since: string } | null;
  approval: { id: number; action: Action; risk: Risk; why: string[]; expires_at: string } | null;
  payment: { amount: number; account: string } | null;
  email: { to: string; subject: string; body: string } | null;
};

export type Event = {
  id: number;
  at: string;
  actor: string;
  event: string;
  // The server's record of a step. Its shape depends on the kind of step.
  data: Record<string, any>;
};

async function send(path: string, body?: unknown): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(API + path, {
      cache: "no-store",
      ...(body === undefined
        ? {}
        : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }),
    });
  } catch {
    throw new Error("Countersign's server did not answer. It may be waking up: try again in a minute.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : `The server refused this (${response.status}).`);
  }
  return response;
}

export async function call<T>(path: string, body?: unknown): Promise<T> {
  return (await send(path, body)).json();
}

/** Starts work on the server. It answers at once, then holds the request open until it is done. */
export async function start(path: string, body: unknown = {}): Promise<void> {
  const response = await send(path, body);
  void response.text().catch(() => {}); // progress arrives through the live stream instead
}

const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
export const money = (paise: number) => rupees.format(paise / 100);
