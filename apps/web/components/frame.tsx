import Link from "next/link";

export function Header() {
  return (
    <header className="border-b border-rule">
      <nav aria-label="Main" className="mx-auto flex max-w-[84rem] flex-wrap items-baseline gap-x-7 gap-y-1 px-5 py-4 md:px-8">
        <Link href="/" className="mr-auto text-xl font-[620] tracking-tight">Countersign</Link>
        <Link href="/desk" className="link py-1">The desk</Link>
        <Link href="/measurements" className="link py-1">Measurements</Link>
        <a href="https://github.com/rakeshnayak2001/countersign" className="link py-1">Code</a>
      </nav>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="mt-auto border-t border-rule">
      <p className="mx-auto max-w-[84rem] px-5 py-6 text-sm text-faded md:px-8">
        Every company, invoice and payment here is fictional. Payments go to a mock ledger and no real money moves.
      </p>
    </footer>
  );
}

export function Problem({ children }: { children: React.ReactNode }) {
  return <p role="alert" className="border-l-4 border-stop bg-sheet px-4 py-3 text-stop">{children}</p>;
}
