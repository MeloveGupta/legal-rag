import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { getStats } from "@/api/law";
import { AskBox } from "@/components/ask-box";
import { AskResult } from "@/components/ask-result";
import { PageIntro } from "@/components/page-intro";
import { Situations } from "@/components/situations";
import { askHref, fullQuestion } from "@/lib/law";
import { SAMPLE_QUESTIONS } from "@/lib/site";

export const metadata: Metadata = {
  title: "Ask",
  // Each question has its own address, and none of them belong in a search engine.
  robots: { index: false },
};

const first = (value: string | string[] | undefined) =>
  (Array.isArray(value) ? value[0] : value)?.trim() ?? "";

export default function AskPage({ searchParams }: PageProps<"/ask">) {
  return (
    <Suspense>
      {searchParams.then(({ q, law, when }) => {
        const question = first(q);
        if (!question) return <NotAsked />;
        const asked = fullQuestion(question, { law: first(law), old: first(when) === "old" });
        return <AskResult key={asked} question={asked} />;
      })}
    </Suspense>
  );
}

function NotAsked() {
  return (
    <>
      <PageIntro title="What happened?" />
      <div className="wrap">
        <div className="max-w-[72rem]">
          <AskBox />
        </div>
        <Suspense>
          <Samples />
        </Suspense>
        <h2 className="subtitle mt-20 mb-6">Or start with one of these</h2>
        <Situations />
      </div>
    </>
  );
}

async function Samples() {
  const stats = await getStats();
  if (stats.data !== "sample") return null;
  return (
    <ul className="mt-6 space-y-2 pl-6">
      {Object.values(SAMPLE_QUESTIONS).map((question) => (
        <li key={question}>
          <Link className="link" href={askHref(question)}>
            {question}
          </Link>
        </li>
      ))}
    </ul>
  );
}
