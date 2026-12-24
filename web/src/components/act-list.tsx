"use client";

import Link from "next/link";
import { useDeferredValue, useState, type ReactNode } from "react";

import { ACT_STATUS, lawHref, periodOf, PERIODS, type ActSummary } from "@/lib/law";
import { printOf } from "@/lib/print";

import { Print } from "./print";

const VIEWS = { wall: "Prints", list: "List" };
type View = keyof typeof VIEWS;

/** The Constitution has articles. Every Act has sections. */
function sections({ id, units }: ActSummary) {
  const unit = id.startsWith("constitution-") ? "article" : "section";
  return `${units.toLocaleString("en-IN")} ${unit}${units === 1 ? "" : "s"}`;
}

/** Every Act, as a wall of prints or as a list. */
export function ActList({ acts }: { acts: ActSummary[] }) {
  const [filter, setFilter] = useState("");
  const [period, setPeriod] = useState<string>();
  const [view, setView] = useState<View>("wall");
  const words = useDeferredValue(filter).toLowerCase().split(/\s+/).filter(Boolean);
  const shown = acts.filter((act) => {
    if (period && periodOf(act.year).name !== period) return false;
    const text = [act.title, act.cite_as, ...act.aliases].join(" ").toLowerCase();
    return words.every((word) => text.includes(word));
  });

  return (
    <>
      <div className="bar max-w-xl">
        <input
          id="act-filter"
          type="search"
          aria-label="Find an Act by name or year"
          placeholder="Find an Act by name or year"
          className="min-h-12 min-w-0 flex-1 px-5 text-xl"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
      </div>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
        <div role="group" aria-label="When the Act was made" className="flex flex-wrap gap-2">
          <Chip pressed={!period} onClick={() => setPeriod(undefined)}>
            All
          </Chip>
          {PERIODS.map(({ name, field }) => (
            <Chip key={name} pressed={period === name} onClick={() => setPeriod(name)}>
              <span
                aria-hidden
                className={`mr-2.5 size-3 rounded-full ring-1 ring-current/30 ${field}`}
              />
              {name}
            </Chip>
          ))}
        </div>
        <div role="group" aria-label="Show the Acts as" className="flex gap-2">
          {(Object.keys(VIEWS) as View[]).map((name) => (
            <Chip key={name} pressed={view === name} onClick={() => setView(name)}>
              {VIEWS[name]}
            </Chip>
          ))}
        </div>
      </div>
      <p role="status" className="mt-6 mb-4 text-muted">
        {shown.length === 1 ? "1 Act" : `${shown.length.toLocaleString("en-IN")} Acts`}
      </p>
      {view === "wall" ? <Wall acts={shown} /> : <List acts={shown} />}
      {shown.length === 0 && (
        <p className="py-6 text-xl">No Act here matches that. Try fewer words, or all periods.</p>
      )}
    </>
  );
}

function Chip({
  pressed,
  onClick,
  children,
}: {
  pressed: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button type="button" className="chip" aria-pressed={pressed} onClick={onClick}>
      {children}
    </button>
  );
}

function Wall({ acts }: { acts: ActSummary[] }) {
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(min(18rem,100%),1fr))] gap-3">
      {acts.map((act) => (
        <li
          key={act.id}
          className="h-96 [contain-intrinsic-size:auto_24rem] [content-visibility:auto]"
        >
          <Link
            href={lawHref(act.id)}
            prefetch={false}
            className={`tile h-full ${periodOf(act.year).field}`}
          >
            <span className="relative z-10 block p-5">
              <span className="label line-clamp-4">{act.title.replace(/^The /, "")}</span>
              <span className="mt-1.5 block text-base">
                {sections(act)}
                {act.status !== "in_force" && `, ${ACT_STATUS[act.status].toLowerCase()}`}
              </span>
            </span>
            <Print
              {...printOf(act.id, act.units)}
              className="absolute top-40 left-1/4 w-[84%] text-print"
            />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function List({ acts }: { acts: ActSummary[] }) {
  return (
    <ul className="border-t border-rule">
      {acts.map((act) => (
        <li
          key={act.id}
          className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-6 border-b border-rule py-4 [contain-intrinsic-size:auto_4rem] [content-visibility:auto] sm:grid-cols-[minmax(0,1fr)_9rem_9rem]"
        >
          <Link
            className="link label col-span-2 sm:col-span-1"
            href={lawHref(act.id)}
            prefetch={false}
          >
            {act.title}
          </Link>
          <span className={act.status === "in_force" ? "text-muted" : "font-semibold text-alert"}>
            {ACT_STATUS[act.status]}
          </span>
          <span className="text-right text-muted tabular-nums">{sections(act)}</span>
        </li>
      ))}
    </ul>
  );
}
