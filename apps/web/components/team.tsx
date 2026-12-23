import type { Event } from "@/lib/api";
import { describe, TEAM, type Member } from "@/lib/story";

const AFTER: Record<Member, Member> = {
  Extractor: "Matcher", Matcher: "Planner", Planner: "Investigator", Investigator: "Reviewer",
  Reviewer: "Policy gate", "Policy gate": "Policy gate",
};

/** Who has worked on the case, who is working now, and who found something. */
export function Team({ events, working, unseen = "Not needed" }: { events: Event[]; working: boolean; unseen?: string }) {
  const moments = events.map(describe).filter((m) => m.member);
  const last = moments.at(-1);
  const now = !working ? null : last ? (last.text === "Nothing needs looking into." ? "Reviewer" : AFTER[last.member!]) : "Extractor";
  return (
    <ol aria-label="The team" className="grid grid-cols-2 border-l border-t border-rule sm:grid-cols-3 xl:grid-cols-6">
      {TEAM.map((name) => {
        const mine = moments.filter((m) => m.member === name);
        const alert = mine.at(-1)?.alert;
        const state = now === name ? "Working" : mine.length ? (alert ? (name === "Policy gate" ? "Stopped it" : "Found something") : mine.at(-1)?.waits ? "Waiting for you" : "Done") : working ? "Waiting" : unseen;
        return (
          <li key={name} data-state={state} className={`border-b border-r border-rule px-3 py-2 ${now === name ? "bg-ink text-sheet" : mine.length ? "bg-sheet" : "text-faded"}`}>
            <span className="block font-[560]">{name}</span>
            <span className={`block text-sm ${alert && now !== name ? "text-stop" : ""}`}>{state}</span>
          </li>
        );
      })}
    </ol>
  );
}
