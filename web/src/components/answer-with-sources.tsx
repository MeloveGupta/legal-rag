"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { lawHref, type Answer, type ProvisionPage } from "@/lib/law";

import { ProvisionBody, type Quote } from "./provision";
import { SourceLinks } from "./source-links";

/**
 * The claims beside the sections they rest on. A thread runs from the chosen claim to the exact
 * words that support it. On a narrow screen each claim carries its quotes instead.
 */
export function AnswerWithSources({ answer, pages }: { answer: Answer; pages: ProvisionPage[] }) {
  const [active, setActive] = useState(0);
  const sheet = useRef<HTMLDivElement>(null);

  const quotes: Quote[] = answer.claims.flatMap((claim, index) =>
    claim.citations.map(({ provision, start, end }) => ({
      provisionId: provision.id,
      start,
      end,
      claim: index,
    })),
  );

  useEffect(() => {
    // Scroll only the sheet, so that the page itself stays where the reader left it.
    const mark = sheet.current?.querySelector('mark[data-active="true"]');
    if (!sheet.current || !mark) return;
    const { top, height } = sheet.current.getBoundingClientRect();
    const place = mark.getBoundingClientRect();
    if (place.top < top || place.bottom > top + height) {
      sheet.current.scrollTop += place.top - top - height / 3;
    }
  }, [active]);

  return (
    <div className="relative grid gap-x-24 gap-y-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <ol className="lg:pt-6">
        {answer.claims.map((claim, index) => (
          <li
            key={index}
            data-claim={index}
            className={`border-t border-rule first:border-t-0 ${index === active ? "" : "lg:text-muted"}`}
          >
            <button
              type="button"
              aria-pressed={index === active}
              onClick={() => setActive(index)}
              className="block w-full pt-5 text-left text-xl leading-snug font-medium lg:pb-1 lg:hover:text-ink"
            >
              {claim.text}
            </button>
            <ul className="hidden flex-wrap gap-x-4 pb-5 lg:flex">
              {claim.citations.map(({ provision }) => (
                <li key={provision.id}>
                  <Link className="link" href={lawHref(provision.id)}>
                    {provision.label}
                  </Link>
                </li>
              ))}
            </ul>
            <ul className="mt-3 mb-6 space-y-3 border-l-2 border-thread pl-4 lg:hidden">
              {claim.citations.map(({ provision, quote, start }) => (
                <li key={`${provision.id}:${start}`}>
                  <q className="font-statute text-lg">
                    <mark className="quote" data-active="true">
                      {quote}
                    </mark>
                  </q>{" "}
                  <Link className="link whitespace-nowrap" href={lawHref(provision.id)}>
                    {provision.label}
                  </Link>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
      <div
        ref={sheet}
        // The sheet scrolls, so a keyboard has to be able to reach it.
        tabIndex={0}
        role="region"
        aria-label="The sections this answer quotes"
        className="overflow-y-auto bg-sheet lg:max-h-[34rem]"
      >
        <SectionSheets pages={pages} quotes={quotes} activeClaim={active} />
      </div>
      <Thread key={active} claim={active} />
    </div>
  );
}

export function SectionSheets({
  pages,
  ...marks
}: {
  pages: ProvisionPage[];
  quotes?: Quote[];
  activeClaim?: number;
}) {
  return pages.map((page) => (
    <article
      key={page.provision.id}
      className="border-ledger bg-sheet p-5 not-first:border-t-8 sm:p-8 lg:p-10"
    >
      <p className="text-muted">{page.act.title}</p>
      <h3 className="mt-1 text-2xl font-semibold">
        <Link className="link" href={lawHref(page.provision.id)}>
          {page.provision.label}
        </Link>{" "}
        {page.provision.heading}
      </h3>
      <div className="my-5 font-statute text-lg leading-[1.6]">
        <ProvisionBody node={page.provision} {...marks} />
      </div>
      <SourceLinks page={page} />
    </article>
  ));
}

/** Draws the lines from a claim to its quotes. It is decoration: the links say the same thing. */
function Thread({ claim }: { claim: number }) {
  const svg = useRef<SVGSVGElement>(null);
  const [paths, setPaths] = useState<string[]>([]);

  useEffect(() => {
    const grid = svg.current?.parentElement;
    const sheet = grid?.querySelector<HTMLElement>('[role="region"]');
    const from = grid?.querySelector(`[data-claim="${claim}"] button`);
    if (!grid || !sheet || !from) return;

    const draw = () => {
      const origin = grid.getBoundingClientRect();
      const frame = sheet.getBoundingClientRect();
      const start = from.getBoundingClientRect();
      const x = start.right - origin.left + 8;
      const y = (start.top + start.bottom) / 2 - origin.top + 8;
      const edge = frame.left - origin.left;
      setPaths(
        [...sheet.querySelectorAll('mark[data-active="true"]')].flatMap((mark) => {
          const line = mark.getClientRects()[0];
          if (line.bottom < frame.top || line.bottom > frame.bottom) return [];
          const end = line.left - origin.left;
          const under = line.bottom - origin.top + 1;
          const middle = (x + edge) / 2;
          return `M${x} ${y}C${middle} ${y} ${middle} ${under} ${edge + 12} ${under}H${end}`;
        }),
      );
    };

    const observer = new ResizeObserver(draw);
    observer.observe(grid);
    sheet.addEventListener("scroll", draw, { passive: true });
    void document.fonts.ready.then(draw);
    return () => {
      observer.disconnect();
      sheet.removeEventListener("scroll", draw);
    };
  }, [claim]);

  return (
    <svg
      ref={svg}
      aria-hidden
      className="pointer-events-none absolute inset-0 hidden size-full overflow-visible lg:block"
    >
      {paths.map((path, index) => (
        <path key={index} className="thread" d={path} pathLength={1} />
      ))}
    </svg>
  );
}
