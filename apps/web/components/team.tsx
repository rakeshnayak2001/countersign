"use client";

import { motion } from "motion/react";
import { Banknote, Bot, Eye, GitCompareArrows, ListChecks, PenLine, ScanText, Search, ShieldCheck, type LucideIcon } from "lucide-react";
import type { Event } from "@/lib/api";
import { describe, TEAM, type Member } from "@/lib/story";

export const ICONS: Record<string, LucideIcon> = {
  Extractor: ScanText, Matcher: GitCompareArrows, Planner: ListChecks, Investigator: Search, Reviewer: Eye,
  "Policy gate": ShieldCheck, You: PenLine, Executor: Banknote, Countersign: Bot,
};

const AFTER: Record<Member, Member> = {
  Extractor: "Matcher", Matcher: "Planner", Planner: "Investigator", Investigator: "Reviewer",
  Reviewer: "Policy gate", "Policy gate": "Policy gate",
};

/** Who is working right now, worked out from the last step that was saved. */
export function whoIsNext(events: Event[]): Member {
  const last = events.map(describe).filter((m) => m.member).at(-1);
  return last ? (last.text === "Nothing needs looking into." ? "Reviewer" : AFTER[last.member!]) : "Extractor";
}

/** Who has worked on the case, who is working now, and who found something. */
export function Team({ events, working, unseen = "Not needed" }: { events: Event[]; working: boolean; unseen?: string }) {
  const moments = events.map(describe).filter((m) => m.member);
  const now = working ? whoIsNext(events) : null;
  const reached = now ? TEAM.indexOf(now) : Math.max(-1, ...moments.map((m) => TEAM.indexOf(m.member!)));
  return (
    <ol aria-label="The team" className="panel grid px-4 py-3 max-md:gap-y-1 md:grid-cols-6 md:px-6 md:py-5">
      {TEAM.map((name, i) => {
        const Icon = ICONS[name]!;
        const mine = moments.filter((m) => m.member === name);
        const alert = mine.at(-1)?.alert;
        const active = now === name;
        const state = active ? "Working" : mine.length ? (alert ? (name === "Policy gate" ? "Stopped it" : "Found something") : mine.at(-1)?.waits ? "Waiting for you" : "Done") : working ? "Waiting" : unseen;
        const look = active ? "bg-brand text-white halo" : !mine.length ? "bg-canvas text-soft" : alert ? "bg-stop-wash text-stop" : mine.at(-1)?.waits ? "bg-hold-wash text-hold" : "bg-ok-wash text-ok";
        return (
          <li key={name} data-state={state} className="relative flex items-center gap-3 py-1 md:flex-col md:gap-2.5 md:py-0 md:text-center">
            {i > 0 && (
              <span aria-hidden="true" className={`absolute left-[calc(-50%+2rem)] right-[calc(50%+2rem)] top-[1.4rem] h-1 overflow-hidden rounded-full max-md:hidden ${active ? "flow" : "bg-line"}`}>
                {!active && <motion.span className="block size-full origin-left bg-brand" initial={false} animate={{ scaleX: i <= reached ? 1 : 0 }} transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }} />}
              </span>
            )}
            <motion.span key={state} initial={{ scale: 0.82 }} animate={{ scale: 1 }} transition={{ type: "spring", duration: 0.4, bounce: 0.3 }} className={`grid size-10 shrink-0 place-items-center rounded-full transition-colors duration-300 md:size-12 ${look}`}><Icon className="size-5 md:size-6" aria-hidden="true" /></motion.span>
            <span className="max-md:flex max-md:flex-1 max-md:justify-between">
              <span className="block font-[640] leading-tight">{name}</span>
              <span className={`block text-sm ${alert && !active ? "font-[600] text-stop" : active ? "font-[600] text-brand-deep" : "text-soft"}`}>{state}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
