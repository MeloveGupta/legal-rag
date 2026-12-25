import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { getAct, getActs, getMappings, getProvision } from "@/api/law";
import { SectionSheets } from "@/components/answer-with-sources";
import { Counterpart } from "@/components/counterpart";
import { Loading } from "@/components/page-intro";
import { SplitPrint } from "@/components/print";
import { SectionLookup } from "@/components/section-lookup";
import { exampleSection, lawHref, readSectionQuery, units, type ProvisionPage } from "@/lib/law";

export const metadata: Metadata = {
  title: "Old to new",
  description:
    "Find the new section that replaced an old one, such as an Indian Penal Code section in the Bharatiya Nyaya Sanhita, and what changed.",
};

export default function OldToNewPage({ searchParams }: PageProps<"/old-to-new">) {
  return (
    <Suspense fallback={<Loading />}>
      {searchParams.then(({ q }) => (
        <Lookup query={(Array.isArray(q) ? q[0] : q)?.trim() ?? ""} />
      ))}
    </Suspense>
  );
}

async function Lookup({ query }: { query: string }) {
  const acts = await getActs();
  const old = acts.filter((act) => act.status === "repealed");
  const lookup = <SectionLookup key={query} query={query} placeholder={exampleSection(old[0])} />;
  if (query) return <Match query={query} lookup={lookup} />;
  return (
    <>
      <Band lookup={lookup}>
        <h1 className="title max-w-xl">Match old sections to new ones</h1>
        <p className="max-w-lg text-xl">
          Type the short name of the Act and the section number. It works in both directions, and
          shows the two texts side by side.
        </p>
      </Band>
      {old.length > 0 && (
        <section className="wrap pt-14">
          <h2 className="subtitle">Old Acts you can look up</h2>
          <ul className="mt-5 max-w-4xl">
            {old.map((act) => (
              <li
                key={act.id}
                className="flex flex-wrap justify-between gap-x-8 border-t border-rule py-4"
              >
                <Link className="link label" href={lawHref(act.id)}>
                  {act.title}
                </Link>
                <span className="text-muted">Short name {act.cite_as}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

const PRINT = { seed: 31, kind: "double" } as const;
const OTHER_PRINT = { seed: 5, kind: "arch" } as const;

/** The coloured top of the page when there is no pair of sections to show. */
function Band({ lookup, children }: { lookup: ReactNode; children: ReactNode }) {
  return (
    <section data-band="vermilion" className="field-vermilion">
      <div className="wrap flex flex-wrap items-center justify-between gap-12 pt-8 pb-14">
        <div className="flex min-w-0 flex-[1_1_24rem] flex-col gap-7">
          {children}
          {lookup}
        </div>
        <SplitPrint
          left={PRINT}
          leftClass="text-print"
          rightClass="text-white"
          className="w-[min(26rem,100%)]"
        />
      </div>
    </section>
  );
}

function Message({ lookup, children }: { lookup: ReactNode; children: ReactNode }) {
  return (
    <Band lookup={lookup}>
      <h1 className="subtitle max-w-xl">{children}</h1>
    </Band>
  );
}

async function Match({ query, lookup }: { query: string; lookup: ReactNode }) {
  const { act, number } = readSectionQuery(query, await getActs());
  if (!act) {
    return (
      <Message lookup={lookup}>
        Which Act is that? Add its short name, or part of its title, to “{query}”.
      </Message>
    );
  }
  if (!number) return <Message lookup={lookup}>Add a section number after {act.cite_as}.</Message>;

  const outline = await getAct(act.id);
  const unit = units(outline?.contents ?? []).find((item) => item.number?.toUpperCase() === number);
  const page = unit && (await getProvision(unit.id));
  if (!page) {
    return (
      <Message lookup={lookup}>
        {act.title} has no section {number}.{" "}
        <Link className="link" href={lawHref(act.id)}>
          See its sections
        </Link>
        .
      </Message>
    );
  }
  return <Comparison page={page} lookup={lookup} />;
}

async function Comparison({ page, lookup }: { page: ProvisionPage; lookup: ReactNode }) {
  const mappings = await getMappings(page.provision);
  const otherIds = mappings.flatMap(({ old, new: successor }) =>
    [old, successor].flatMap((side) =>
      side && side.id.split("/")[0] !== page.act.id ? [side.id] : [],
    ),
  );
  const found = await Promise.all([...new Set(otherIds)].map(getProvision));
  const others = new Map(found.flatMap((other) => (other ? [[other.provision.id, other]] : [])));

  const fromOld = page.act.status === "repealed";
  const counterparts = mappings.flatMap(
    ({ old, new: successor }) => (fromOld ? successor : old) ?? [],
  );
  const [only, another] = counterparts;
  const other = another ? `${counterparts.length} sections` : (only?.label ?? "None");

  return (
    <>
      <section data-band="vermilion" className="field-vermilion">
        <div className="wrap flex flex-col items-center gap-10 pt-6 pb-14">
          <h1 className="sr-only">Old and new law for {page.provision.label}</h1>
          <div className="grid w-full items-center gap-8 lg:grid-cols-[1fr_minmax(0,24rem)_1fr]">
            <Side name="Old law" label={fromOld ? page.provision.label : other} />
            <SplitPrint
              left={PRINT}
              right={only ? PRINT : OTHER_PRINT}
              leftClass="text-print"
              rightClass="text-white"
              className="w-full max-w-sm"
            />
            <Side name="New law" label={fromOld ? other : page.provision.label} />
          </div>
          <div className="w-full max-w-xl">{lookup}</div>
        </div>
      </section>
      <div className="wrap pt-14">
        <div className="max-w-3xl space-y-6 text-xl">
          {mappings.length === 0 && (
            <p>No old or new counterpart is recorded for {page.provision.label}.</p>
          )}
          {mappings.map((result, index) => (
            <div key={index}>
              <Counterpart result={result} viewing={page.provision.id} />
            </div>
          ))}
        </div>
        <div className="mt-14 grid grid-cols-1 items-start gap-x-16 gap-y-6 lg:grid-cols-2">
          <SectionSheets pages={[page]} />
          {others.size > 0 && (
            <div>
              <SectionSheets pages={[...others.values()]} />
            </div>
          )}
        </div>
      </div>
    </>
  );
}

function Side({ name, label }: { name: string; label: string }) {
  return (
    <div>
      <p className="font-semibold">{name}</p>
      <p className="mt-2 text-[clamp(3.25rem,6.4vw,6.25rem)] leading-[0.88] font-semibold tracking-[-0.06em] text-balance">
        {label}
      </p>
    </div>
  );
}
