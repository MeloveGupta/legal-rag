import Link from "next/link";
import { Suspense } from "react";

import { getActs, getProvision, getStats } from "@/api/law";
import { serverApi } from "@/api/server";
import { AnswerWithSources } from "@/components/answer-with-sources";
import { AskBox } from "@/components/ask-box";
import { SectionLookup } from "@/components/section-lookup";
import { askHref, citedPages, exampleSection } from "@/lib/law";
import { SAMPLE_QUESTIONS } from "@/lib/site";

export default function Home() {
  return (
    <>
      <div className="wrap pt-6 pb-12 sm:pt-10">
        <h1 className="title max-w-3xl">
          Ask about Indian law and see the exact words behind the answer
        </h1>
        <div className="mt-7 max-w-4xl">
          <AskBox />
        </div>
        <Suspense fallback={<div className="min-h-[36rem]" />}>
          <Example />
        </Suspense>
      </div>
      <section className="bg-ledger-deep py-14">
        <div className="wrap grid gap-x-24 gap-y-12 lg:grid-cols-2">
          <div>
            <h2 className="subtitle">Have an old section number?</h2>
            <p className="mt-3 mb-5 max-w-xl">
              The Indian Penal Code, the Code of Criminal Procedure and the Evidence Act were
              replaced on 1 July 2024. Type an old or a new section to see its counterpart and what
              changed.
            </p>
            <Suspense fallback={<SectionLookup />}>
              <Lookup />
            </Suspense>
          </div>
          <div>
            <h2 className="subtitle">Prefer to read the Act yourself?</h2>
            <Suspense fallback={<p className="mt-3">Counting the Acts…</p>}>
              <Library />
            </Suspense>
          </div>
        </div>
      </section>
      <section className="wrap pt-14">
        <h2 className="subtitle">When it will not answer</h2>
        <div className="mt-5 grid gap-x-24 gap-y-6 text-lg lg:grid-cols-2">
          <p>
            If the Acts here do not cover your question, Pramaan says so and lists the closest
            sections. It does not guess.
          </p>
          <p>
            It runs on free services, so AI answers can run out for the day. Searching and
            reading the Acts, and matching old sections to new ones, still work.
          </p>
        </div>
      </section>
    </>
  );
}

async function Example() {
  // Only the sample has a prepared answer. With real data, asking here would use up a free one.
  const stats = await getStats();
  if (stats.data !== "sample") return null;

  const api = await serverApi();
  const { data: answer } = await api.POST("/api/v1/ask", {
    body: { question: SAMPLE_QUESTIONS.answered },
  });
  if (!answer) return null;
  const pages = await citedPages(answer, getProvision);
  const others = [SAMPLE_QUESTIONS.notCovered, SAMPLE_QUESTIONS.limitReached];

  return (
    <>
      <p className="mt-4">
        Or try{" "}
        {others.map((question, index) => (
          <span key={question}>
            {index > 0 && " or "}
            <Link className="link" href={askHref(question)}>
              {question}
            </Link>
          </span>
        ))}
      </p>
      <section className="mt-12" aria-labelledby="example">
        <h2 id="example" className="subtitle mb-6">
          <Link className="link" href={askHref(answer.question)}>
            {answer.question}
          </Link>
        </h2>
        <AnswerWithSources answer={answer} pages={pages} />
      </section>
    </>
  );
}

async function Lookup() {
  const acts = await getActs();
  const old = acts.find((act) => act.status === "repealed");
  return <SectionLookup placeholder={exampleSection(old)} />;
}

async function Library() {
  const stats = await getStats();
  const count = new Intl.NumberFormat("en-IN");
  return (
    <>
      <p className="mt-3 mb-5 max-w-xl">
        There are {count.format(stats.acts)} Acts here with {count.format(stats.units)} sections,
        articles and rules. Each has its own page and links to the official PDF.
      </p>
      <Link href="/acts" className="button">
        Browse the Acts
      </Link>
    </>
  );
}
