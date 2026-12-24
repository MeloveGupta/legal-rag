import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { getAct, getActs, getMappings, getProvision } from "@/api/law";
import { SectionSheets } from "@/components/answer-with-sources";
import { Counterpart } from "@/components/counterpart";
import { Loading, PageIntro } from "@/components/page-intro";
import { SectionLookup } from "@/components/section-lookup";
import { exampleSection, lawHref, readSectionQuery, units, type ProvisionPage } from "@/lib/law";

export const metadata: Metadata = {
  title: "Old to new",
  description:
    "Find the new section that replaced an old one, such as an Indian Penal Code section in the Bharatiya Nyaya Sanhita, and what changed.",
};

export default function OldToNewPage({ searchParams }: PageProps<"/old-to-new">) {
  return (
    <>
      <PageIntro title="Match old sections to new ones">
        <p>
          Type the short name of the Act and the section number. It works in both directions, and
          shows the two texts side by side.
        </p>
      </PageIntro>
      <Suspense fallback={<Loading />}>
        {searchParams.then(({ q }) => (
          <Lookup query={(Array.isArray(q) ? q[0] : q)?.trim() ?? ""} />
        ))}
      </Suspense>
    </>
  );
}

async function Lookup({ query }: { query: string }) {
  const acts = await getActs();
  const old = acts.filter((act) => act.status === "repealed");
  return (
    <div className="wrap">
      <SectionLookup key={query} query={query} placeholder={exampleSection(old[0])} />
      {query ? (
        <div className="mt-10">
          <Match query={query} />
        </div>
      ) : old.length > 0 ? (
        <section className="mt-10">
          <h2 className="subtitle">Old Acts you can look up</h2>
          <ul className="mt-3 space-y-1 text-lg">
            {old.map((act) => (
              <li key={act.id}>
                <Link className="link" href={lawHref(act.id)}>
                  {act.title}
                </Link>
                , short name {act.cite_as}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

const Message = ({ children }: { children: ReactNode }) => (
  <p className="max-w-2xl text-xl">{children}</p>
);

async function Match({ query }: { query: string }) {
  const { act, number } = readSectionQuery(query, await getActs());
  if (!act) {
    return <Message>Which Act is that? Add its short name, or part of its title, to “{query}”.</Message>;
  }
  if (!number) return <Message>Add a section number after {act.cite_as}.</Message>;

  const outline = await getAct(act.id);
  const unit = units(outline?.contents ?? []).find(
    (item) => item.number?.toUpperCase() === number,
  );
  const page = unit && (await getProvision(unit.id));
  if (!page) {
    return (
      <Message>
        {act.title} has no section {number}.{" "}
        <Link className="link" href={lawHref(act.id)}>
          See its sections
        </Link>
        .
      </Message>
    );
  }
  return <Comparison page={page} />;
}

async function Comparison({ page }: { page: ProvisionPage }) {
  const mappings = await getMappings(page.provision);
  const otherIds = mappings.flatMap(({ old, new: successor }) =>
    [old, successor].flatMap((side) =>
      side && side.id.split("/")[0] !== page.act.id ? [side.id] : [],
    ),
  );
  const found = await Promise.all([...new Set(otherIds)].map(getProvision));
  const others = new Map(found.flatMap((other) => (other ? [[other.provision.id, other]] : [])));
  return (
    <>
      <div className="max-w-2xl space-y-5 border-l-4 border-thread pl-5 text-xl">
        {mappings.length === 0 && (
          <p>No old or new counterpart is recorded for {page.provision.label}.</p>
        )}
        {mappings.map((result, index) => (
          <div key={index}>
            <Counterpart result={result} viewing={page.provision.id} />
          </div>
        ))}
      </div>
      <div className="mt-10 grid items-start gap-6 lg:grid-cols-2">
        <SectionSheets pages={[page]} />
        {others.size > 0 && (
          <div>
            <SectionSheets pages={[...others.values()]} />
          </div>
        )}
      </div>
    </>
  );
}
