import Link from "next/link";
import { Journey } from "@/components/journey";

export default function Home() {
  return (
    <>
      <Journey />
      <section className="border-t border-rule bg-sheet">
        <div className="mx-auto grid max-w-[84rem] gap-10 px-5 py-20 md:grid-cols-[2fr_3fr] md:px-8">
          <h2 className="text-4xl">The AI can ask. Only the rules can allow.</h2>
          <div className="max-w-[38rem] space-y-5">
            <p>
              An invoice is written by a stranger, and it can contain text meant to trick an AI. So no agent here can approve
              anything. Each action goes through a short list of rules in ordinary code, which look up the facts in the company’s own records.
            </p>
            <p>
              To test this, every agent was replaced with one that agrees with everything. That team handled 88 test invoices, 68
              of them risky. None of the 68 was paid without a person.
            </p>
            <p><Link href="/measurements" className="link">See what has been measured, and what hasn’t</Link></p>
          </div>
        </div>
      </section>
      <section className="mx-auto max-w-[84rem] px-5 py-20 md:px-8">
        <h2 className="text-4xl">Sit at the desk</h2>
        <p className="mt-4 max-w-[38rem]">Twelve invoices are waiting. Some are routine and some are not. No sign-up needed.</p>
        <Link href="/desk" className="button button-main mt-6">Open the desk</Link>
      </section>
    </>
  );
}
