import Link from "next/link";

import { getStats } from "@/api/law";
import { MAKER, REPOSITORY } from "@/lib/site";

import { Logo } from "./logo";

const PAGES = [
  ["/search", "Search"],
  ["/acts", "Acts"],
  ["/old-to-new", "Old to new"],
  ["/results", "Results"],
  ["/about", "About"],
];

export function Header() {
  return (
    <header>
      <div className="wrap flex flex-wrap items-center justify-between gap-x-8 py-3">
        <a href="#main" className="button sr-only focus:not-sr-only">
          Skip to the page
        </a>
        <Link
          href="/"
          className="flex min-h-11 items-center gap-2.5 text-[1.4rem] font-bold tracking-[-0.03em]"
        >
          <Logo className="h-6" />
          Pramaan
        </Link>
        <Link href="/ask" className="ask-link button min-h-11 sm:order-last">
          Ask
        </Link>
        <nav aria-label="Main" className="-mx-1.5 flex flex-wrap max-sm:w-full sm:ml-auto">
          {PAGES.map(([href, name]) => (
            <Link
              key={href}
              href={href}
              className="flex min-h-11 items-center px-1.5 text-base font-medium hover:underline sm:px-3.5"
            >
              {name}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}

/** Shown on every page while the API serves the invented Act, so nobody mistakes it for law. */
export async function SampleNotice() {
  const stats = await getStats();
  if (stats.data !== "sample") return null;
  return (
    <p role="note" className="field-yellow text-base">
      <span className="wrap block py-2">
        <strong>Sample data.</strong> Until the real Acts are loaded, the Acts and answers here are
        invented. They are not law. Only the example on the homepage is real.
      </span>
    </p>
  );
}

export function Footer() {
  return (
    <footer className="mt-auto border-t border-rule">
      <div className="wrap flex flex-wrap justify-between gap-x-16 gap-y-3 py-8 text-base text-muted">
        <p className="max-w-xl">
          Pramaan gives information, not legal advice. For a decision that matters, read the Act and
          ask a lawyer.
        </p>
        <p className="flex flex-wrap gap-x-7 gap-y-2">
          <span className="font-semibold text-text">
            Made by{" "}
            <a className="link" href={MAKER.url}>
              {MAKER.name}
            </a>
          </span>
          <Link className="link" href="/about">
            How it works
          </Link>
          <a className="link" href={REPOSITORY}>
            Code on GitHub
          </a>
        </p>
      </div>
    </footer>
  );
}
