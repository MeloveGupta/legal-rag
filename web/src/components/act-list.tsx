"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { ACT_STATUS, lawHref, type ActSummary } from "@/lib/law";

export function ActList({ acts }: { acts: ActSummary[] }) {
  const [filter, setFilter] = useState("");
  const words = useDeferredValue(filter).toLowerCase().split(/\s+/).filter(Boolean);
  const shown = acts.filter((act) => {
    const text = `${act.title} ${act.cite_as}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });

  return (
    <>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <input
          id="act-filter"
          type="search"
          aria-label="Find an Act by name or year"
          placeholder="Find an Act by name or year"
          className="field max-w-xl"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
        <p role="status">
          {shown.length === 1 ? "1 Act" : `${shown.length.toLocaleString("en-IN")} Acts`}
        </p>
      </div>
      <ul className="mt-8 border-t-2 border-ink">
        {shown.map((act) => (
          <li
            key={act.id}
            className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-6 border-b border-rule py-4 [content-visibility:auto] sm:grid-cols-[minmax(0,1fr)_9rem_9rem]"
          >
            <Link className="link col-span-2 text-xl font-medium sm:col-span-1" href={lawHref(act.id)}>
              {act.title}
            </Link>
            <span className={act.status === "in_force" ? "text-muted" : "font-semibold text-thread"}>
              {ACT_STATUS[act.status]}
            </span>
            <span className="text-right text-muted">
              {act.units} {act.units === 1 ? "section" : "sections"}
            </span>
          </li>
        ))}
      </ul>
      {shown.length === 0 && (
        <p className="py-6 text-lg">No Act here matches “{filter}”. Try fewer words.</p>
      )}
    </>
  );
}
