import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { getMappings, getProvision } from "@/api/law";
import { Counterpart } from "@/components/counterpart";
import { Loading } from "@/components/page-intro";
import { ProvisionBody } from "@/components/provision";
import { SourceLinks } from "@/components/source-links";
import { lawHref, type ProvisionNode, type ProvisionPage, type ProvisionRef } from "@/lib/law";

type Props = PageProps<"/acts/[act]/[...path]">;

const provisionId = async (params: Props["params"]) => {
  const { act, path } = await params;
  return [act, ...path].join("/");
};

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const page = await getProvision(await provisionId(params));
  if (!page) return {};
  const { label, heading, id } = page.provision;
  return {
    title: [label, heading].filter(Boolean).join(", "),
    description: `The text of ${label} of ${page.act.title}.`,
    // A link to one sub-section shows the whole section, so search engines need only the section.
    alternates: { canonical: lawHref(id) },
  };
}

export default function SectionPage({ params }: Props) {
  return (
    <Suspense fallback={<Loading />}>
      {provisionId(params).then((id) => (
        <Section id={id} />
      ))}
    </Suspense>
  );
}

async function Section({ id }: { id: string }) {
  const page = await getProvision(id);
  if (!page) notFound();
  const { act, provision, breadcrumbs } = page;
  return (
    <div className="wrap pt-6 sm:pt-10">
      <nav aria-label="Where this section is" className="flex flex-wrap gap-x-2">
        <Link className="link" href={lawHref(act.id)}>
          {act.title}
        </Link>
        {breadcrumbs.map((crumb) => (
          <span key={crumb.id}>
            /{" "}
            <Link className="link" href={lawHref(crumb.id)}>
              {crumb.heading ?? crumb.label}
            </Link>
          </span>
        ))}
      </nav>
      <h1 className="title mt-5">{provision.heading ?? provision.label}</h1>
      <p className="mt-4 text-xl">
        {provision.heading && provision.label}
        {act.status === "repealed" && (
          <strong className="text-alert"> This Act has been repealed.</strong>
        )}
      </p>
      <div className="mt-10 grid grid-cols-1 items-start gap-x-14 gap-y-10 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <article className="border-t-[3px] border-text pt-7">
          <div className="mb-8 max-w-[42rem] font-statute text-[1.35rem] leading-[1.6]">
            <ProvisionBody node={provision} target={id === provision.id ? undefined : id} />
          </div>
          <SourceLinks page={page} />
        </article>
        <Suspense>
          <Counterparts node={provision} />
        </Suspense>
      </div>
      <Neighbours {...page} />
    </div>
  );
}

async function Counterparts({ node }: { node: ProvisionNode }) {
  const mappings = await getMappings(node);
  if (mappings.length === 0) return null;
  return (
    <aside>
      <h2 className="subtitle">Old and new law</h2>
      <ul className="mt-3 space-y-6">
        {mappings.map((result, index) => (
          <li key={index}>
            <Counterpart result={result} viewing={node.id} />
          </li>
        ))}
      </ul>
    </aside>
  );
}

function Neighbours({ previous, next }: Pick<ProvisionPage, "previous" | "next">) {
  if (!previous && !next) return null;
  return (
    <nav
      aria-label="Sections before and after"
      className="mt-14 grid gap-6 border-t border-rule pt-6 sm:grid-cols-2"
    >
      <div>{previous && <Neighbour name="Previous" section={previous} />}</div>
      <div className="sm:text-right">{next && <Neighbour name="Next" section={next} />}</div>
    </nav>
  );
}

function Neighbour({ name, section }: { name: string; section: ProvisionRef }) {
  return (
    <>
      {name}
      <br />
      <Link className="link text-lg font-semibold" href={lawHref(section.id)}>
        {section.label} {section.heading}
      </Link>
    </>
  );
}
