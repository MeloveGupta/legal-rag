import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { getAct } from "@/api/law";
import { Loading, PageIntro } from "@/components/page-intro";
import {
  ACT_STATUS,
  isContainer,
  lawHref,
  printedNumber,
  PROVISION_STATUS,
  type OutlineItem,
} from "@/lib/law";

/** Schedule entries often have no heading, so their first words stand in for one. */
const nameOf = ({ heading, opening, kind, number }: OutlineItem) =>
  heading ?? opening ?? `${kind[0].toUpperCase()}${kind.slice(1)} ${number ?? ""}`.trim();

type Props = PageProps<"/acts/[act]">;

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const found = await getAct((await params).act);
  return found ? { title: found.act.title } : {};
}

export default function ActPage({ params }: Props) {
  return (
    <Suspense fallback={<Loading />}>
      {params.then(({ act }) => (
        <ActContents id={act} />
      ))}
    </Suspense>
  );
}

async function ActContents({ id }: { id: string }) {
  const found = await getAct(id);
  if (!found) notFound();
  const { act, act_number, contents, source } = found;
  return (
    <>
      <PageIntro title={act.title}>
        <p>
          <span className={act.status === "in_force" ? "" : "font-semibold text-thread"}>
            {ACT_STATUS[act.status]}
          </span>
          {act_number && `. Act ${act_number}`}. Cited as {act.cite_as}
          {act.aliases.length > 0 && `, also called ${act.aliases.join(" or ")}`}.
        </p>
        <p className="mt-2">
          <a className="link" href={source.url}>
            Official PDF
          </a>
          , {source.publisher}
        </p>
      </PageIntro>
      <div className="wrap">
        <div className="max-w-4xl bg-sheet px-5 py-6 sm:px-10 sm:py-8">
          <Outline items={contents} />
        </div>
      </div>
    </>
  );
}

function Outline({ items }: { items: OutlineItem[] }) {
  return (
    <ul>
      {items.map((item) =>
        isContainer(item.kind) ? (
          <li key={item.id} className="not-first:mt-9">
            <h2 className="mb-2 text-xl font-semibold">
              <Link className="link" href={lawHref(item.id)}>
                {[printedNumber(item), item.heading].filter(Boolean).join(": ")}
              </Link>
            </h2>
            <Outline items={item.children} />
          </li>
        ) : (
          <li key={item.id} className="border-t border-ledger">
            <Link href={lawHref(item.id)} className="flex gap-3 py-2.5 hover:underline">
              <span className="min-w-10 shrink-0 tabular-nums">{printedNumber(item)}</span>
              <span>
                {nameOf(item)}
                {item.status !== "in_force" && (
                  <span className="text-thread"> ({PROVISION_STATUS[item.status].toLowerCase()})</span>
                )}
              </span>
            </Link>
          </li>
        ),
      )}
    </ul>
  );
}
