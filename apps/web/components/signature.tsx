"use client";

import { motion } from "motion/react";

/** A line to sign on. The pen stroke is drawn when `signed` becomes true. */
export function Signature({ signed, label }: { signed: boolean; label: string }) {
  return (
    <div>
      <svg viewBox="0 0 320 70" className="block h-16 w-full max-w-72" aria-hidden="true">
        <line x1="0" y1="60" x2="320" y2="60" stroke="#b9bedb" strokeWidth="1.500" strokeDasharray="4 5" />
        <motion.path
          initial={false}
          animate={{ pathLength: signed ? 1 : 0, opacity: signed ? 1 : 0 }}
          transition={{ pathLength: { duration: signed ? 0.95 : 0, ease: [0.45, 0.05, 0.4, 1] }, opacity: { duration: 0.01 } }}
          fill="none" stroke="var(--color-brand)" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"
          d="M14 50 C26 22 44 6 49 14 C55 25 30 58 38 59 C47 60 58 33 66 34 C72 35 62 54 70 54 C79 54 86 33 93 35 C99 37 90 54 98 54 C108 53 118 12 129 10 C137 10 116 57 125 57 C134 56 143 35 151 36 C157 38 149 54 157 53 C167 52 173 35 181 37 C186 39 180 53 188 52 C204 50 214 26 226 30 C234 34 218 51 229 51 C250 50 272 38 302 41"
        />
      </svg>
      <p className="text-sm text-soft">{label}</p>
    </div>
  );
}
