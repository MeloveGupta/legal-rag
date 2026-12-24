import Link from "next/link";

import { getStats } from "@/api/law";
import { REPOSITORY } from "@/lib/site";

const PAGES = [
  ["/search", "Search"],
  ["/acts", "Acts"],
  ["/old-to-new", "Old to new"],
  ["/results", "Results"],
  ["/about", "About"],
];

export function Header() {
  return (
    <header className="wrap flex flex-wrap items-center justify-between gap-x-8 gap-y-1 py-4">
      <a
        href="#main"
        className="button sr-only focus:not-sr-only"
      >
        Skip to the page
      </a>
      <Link href="/" className="text-2xl font-bold">
        Pramaan{" "}
        <span lang="hi" className="font-semibold">
          प्रमाण
        </span>
      </Link>
      <nav aria-label="Main" className="-mx-2 flex flex-wrap">
        {PAGES.map(([href, name]) => (
          <Link key={href} href={href} className="px-2 py-2.5 hover:underline sm:px-3">
            {name}
          </Link>
        ))}
      </nav>
    </header>
  );
}

/** Shown on every page while the API serves the invented Act, so nobody mistakes it for law. */
export async function SampleNotice() {
  const stats = await getStats();
  if (stats.data !== "sample") return null;
  return (
    <p role="note" className="bg-band text-[#e6f0e6]">
      <span className="wrap block py-2">
        <strong>Sample data.</strong> The Acts and answers here are invented, to show how the
        product will work. They are not law.
      </span>
    </p>
  );
}

export function Footer() {
  return (
    <footer className="mt-auto bg-band text-[#e6f0e6]">
      <div className="wrap flex flex-wrap justify-between gap-x-16 gap-y-4 py-10">
        <p className="max-w-xl">
          Pramaan gives information, not legal advice. For a decision that matters, read the Act
          and ask a lawyer.
        </p>
        <p className="flex flex-wrap gap-x-6">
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
