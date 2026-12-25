"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { lawHref, type Answer, type ProvisionPage } from "@/lib/law";
import { readable } from "@/lib/tables";

import { Logo } from "./logo";
import { OutOfDate } from "./missing-change";
import { ProvisionBody, type Quote } from "./provision";
import { SourceLinks } from "./source-links";

/**
 * The claims beside the sections they rest on. Choosing a claim marks the exact words that support
 * it. On a narrow screen each claim carries its quotes instead.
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
    <div className="grid grid-cols-1 items-start gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <ol className="flex flex-col gap-1 max-lg:gap-8">
        {answer.claims.map((claim, index) => (
          <li
            key={index}
            className={`rounded transition-colors lg:p-6 ${index === active ? "lg:bg-tint" : ""}`}
          >
            <button
              type="button"
              aria-pressed={index === active}
              onClick={() => setActive(index)}
              className="block w-full text-left text-[1.6rem] leading-[1.2] font-semibold tracking-[-0.03em]"
            >
              {claim.text}
            </button>
            <ul className="mt-2.5 hidden flex-wrap gap-x-5 text-base text-ink lg:flex">
              {claim.citations.map(({ provision, missing_change }) => (
                <li key={provision.id} className="flex items-center gap-2">
                  <Logo className="h-4" />
                  <Link className="link" href={lawHref(provision.id)}>
                    {provision.label}
                  </Link>
                  {missing_change && <OutOfDate />}
                </li>
              ))}
            </ul>
            <ul className="mt-4 space-y-3 lg:hidden">
              {claim.citations.map(({ provision, quote, start, missing_change }) => (
                <li key={`${provision.id}:${start}`}>
                  <q className="font-statute text-xl leading-relaxed">
                    <mark className="quote" data-active="true">
                      {readable(quote)}
                    </mark>
                  </q>{" "}
                  <Link className="link whitespace-nowrap" href={lawHref(provision.id)}>
                    {provision.label}
                  </Link>
                  {missing_change && <OutOfDate />}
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
        className="overflow-y-auto lg:max-h-[42rem] lg:[mask-image:linear-gradient(black_85%,transparent)] lg:pb-16"
      >
        <SectionSheets pages={pages} quotes={quotes} activeClaim={active} />
      </div>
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
    <article key={page.provision.id} className="border-t-[3px] border-text pt-5 pb-10">
      <p className="text-base text-muted">{page.act.title}</p>
      <h2 className="subtitle mt-1">
        <Link className="link" href={lawHref(page.provision.id)}>
          {page.provision.label}
        </Link>{" "}
        {page.provision.heading}
      </h2>
      <div className="my-6 font-statute text-xl leading-[1.6]">
        <ProvisionBody node={page.provision} {...marks} />
      </div>
      <SourceLinks page={page} />
    </article>
  ));
}
