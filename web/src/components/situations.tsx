import Link from "next/link";

import { askHref } from "@/lib/law";
import { SITUATIONS } from "@/lib/site";

import { Print } from "./print";

export function Situations() {
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {SITUATIONS.map(({ title, question, field, print }) => (
        <li key={title}>
          {/* Not prefetched: opening one can use up a free answer. */}
          <Link href={askHref(question)} prefetch={false} className={`tile h-[26rem] ${field}`}>
            <span className="subtitle relative z-10 block max-w-[17rem] p-6 font-semibold">
              {title}
            </span>
            <Print {...print} className="absolute top-32 left-1/3 w-4/5 text-print" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
