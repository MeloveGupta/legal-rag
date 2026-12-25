import type { Metadata } from "next";
import Form from "next/form";
import Link from "next/link";
import { Suspense } from "react";

import { searchActs } from "@/api/law";
import { Loading, PageIntro } from "@/components/page-intro";
import { askHref, lawHref, type SearchHit } from "@/lib/law";
import { readable } from "@/lib/tables";

export const metadata: Metadata = {
  title: "Search",
  description: "Search the text of Indian Acts by word or section number.",
  robots: { index: false },
};

export default function SearchPage({ searchParams }: PageProps<"/search">) {
  return (
    <>
      <PageIntro title="Search the Acts">
        <p>
          Type words from the law, or a section such as IPC 420. Search uses no AI, so it still
          works when the day’s free answers have run out.
        </p>
      </PageIntro>
      <Suspense fallback={<Loading />}>
        {searchParams.then(({ q }) => (
          <Search query={(Array.isArray(q) ? q[0] : q)?.trim() ?? ""} />
        ))}
      </Suspense>
    </>
  );
}

function Search({ query }: { query: string }) {
  return (
    <div className="wrap">
      <Form action="/search" key={query} className="bar max-w-3xl">
        <input
          id="search"
          type="search"
          name="q"
          aria-label="Words or a section number"
          className="min-h-13 min-w-0 flex-1 px-5 text-xl"
          minLength={2}
          maxLength={1000}
          required
          defaultValue={query}
        />
        <button className="button shrink-0">Search</button>
      </Form>
      {query && (
        <Suspense key={query} fallback={<p className="mt-10 text-lg">Searching…</p>}>
          <Results query={query} />
        </Suspense>
      )}
    </div>
  );
}

async function Results({ query }: { query: string }) {
  const hits = await searchActs(query);
  if (!hits) {
    return (
      <p className="mt-10 text-lg">Please search with at least 2 and at most 1,000 characters.</p>
    );
  }
  if (hits.length === 0) {
    return (
      <div className="mt-10 max-w-2xl space-y-3 text-lg">
        <p className="text-xl font-semibold">No section matches “{query}”.</p>
        <p>
          Search looks for the words themselves, so try the ones an Act would use. “Theft” finds
          more than “stealing”. To search a repealed Act, include its name.
        </p>
      </div>
    );
  }
  return (
    <>
      <p className="mt-10">
        The {hits.length === 1 ? "best match" : `${hits.length} best matches`}, closest first. Want
        an answer instead?{" "}
        <Link className="link" href={askHref(query)}>
          Ask this as a question
        </Link>
      </p>
      <ol className="mt-6 max-w-4xl">
        {hits.map((hit) => (
          <Hit key={hit.provision.id} hit={hit} query={query} />
        ))}
      </ol>
    </>
  );
}

function Hit({ hit: { provision, act_title, snippet }, query }: { hit: SearchHit; query: string }) {
  return (
    <li className="border-t border-rule py-7">
      <h2 className="label">
        <Link className="link" href={lawHref(provision.id)}>
          {provision.label}
        </Link>{" "}
        {provision.heading}
      </h2>
      <p className="text-muted">{act_title}</p>
      <p className="mt-3 font-statute text-xl leading-relaxed">
        <Snippet text={readable(snippet)} query={query} />
      </p>
    </li>
  );
}

const WORD = /([\p{L}\p{N}]{4,})/u;
const stem = (word: string) => word.slice(0, 5).toLowerCase();

/** Puts the words shared with the query in bold, matching word beginnings as the API does. */
function Snippet({ text, query }: { text: string; query: string }) {
  const wanted = new Set(
    query
      .split(WORD)
      .filter((part) => WORD.test(part))
      .map(stem),
  );
  return text
    .split(WORD)
    .map((part, index) =>
      WORD.test(part) && wanted.has(stem(part)) ? <strong key={index}>{part}</strong> : part,
    );
}
