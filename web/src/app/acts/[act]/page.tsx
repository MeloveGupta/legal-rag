import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { getAct } from "@/api/law";
import { Loading } from "@/components/page-intro";
import { Print } from "@/components/print";
import {
  ACT_STATUS,
  isContainer,
  lawHref,
  periodOf,
  printedNumber,
  PROVISION_STATUS,
  type OutlineItem,
} from "@/lib/law";
import { printOf } from "@/lib/print";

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
      <header className={`relative overflow-hidden ${periodOf(act.year).field}`}>
        <Print
          {...printOf(act.id, act.units)}
          className="absolute top-10 right-[-4rem] w-[min(34rem,80%)] text-print opacity-30 sm:right-[4%] sm:opacity-70"
        />
        <div className="wrap relative flex min-h-[27rem] flex-col justify-end gap-6 pt-16 pb-10">
          <h1 className="title max-w-4xl">{act.title}</h1>
          <p className="max-w-2xl font-medium">
            {ACT_STATUS[act.status]}
            {act_number && `. Act ${act_number}`}. Cited as {act.cite_as}
            {act.aliases.length > 0 && `, also called ${act.aliases.join(" or ")}`}.
          </p>
        </div>
      </header>
      <div className="wrap pt-12">
        <p className="mb-10">
          <a className="link" href={source.url}>
            Official PDF
          </a>
          , {source.publisher}
        </p>
        <div className="max-w-4xl">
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
            <h2 className="label mb-3">
              <Link className="link" href={lawHref(item.id)}>
                {[printedNumber(item), item.heading].filter(Boolean).join(": ")}
              </Link>
            </h2>
            <Outline items={item.children} />
          </li>
        ) : (
          <li key={item.id} className="border-t border-rule">
            <Link href={lawHref(item.id)} className="flex gap-3 py-3 hover:underline">
              <span className="min-w-10 shrink-0 tabular-nums">{printedNumber(item)}</span>
              <span>
                {nameOf(item)}
                {item.status !== "in_force" && (
                  <span className="text-alert">
                    {" "}
                    ({PROVISION_STATUS[item.status].toLowerCase()})
                  </span>
                )}
              </span>
            </Link>
          </li>
        ),
      )}
    </ul>
  );
}
