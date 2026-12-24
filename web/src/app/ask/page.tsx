import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { getStats } from "@/api/law";
import { AskBox } from "@/components/ask-box";
import { AskResult } from "@/components/ask-result";
import { PageIntro } from "@/components/page-intro";
import { askHref } from "@/lib/law";
import { SAMPLE_QUESTIONS } from "@/lib/site";

export const metadata: Metadata = {
  title: "Ask",
  // Each question has its own address, and none of them belong in a search engine.
  robots: { index: false },
};

export default function AskPage({ searchParams }: PageProps<"/ask">) {
  return (
    <Suspense>
      {searchParams.then(({ q }) => {
        const question = (Array.isArray(q) ? q[0] : q)?.trim() ?? "";
        return question ? <Asked question={question} /> : <NotAsked />;
      })}
    </Suspense>
  );
}

function Asked({ question }: { question: string }) {
  return (
    <div className="wrap pt-4 sm:pt-6">
      <h1 className="sr-only">Answer to: {question}</h1>
      <div className="max-w-4xl">
        <AskBox key={question} question={question} />
      </div>
      <AskResult key={`answer to ${question}`} question={question} />
    </div>
  );
}

async function NotAsked() {
  const stats = await getStats();
  return (
    <>
      <PageIntro title="What do you want to know?" />
      <div className="wrap">
        <div className="max-w-4xl">
          <AskBox />
        </div>
        {stats.data === "sample" && (
          <ul className="mt-6 space-y-2">
            {Object.values(SAMPLE_QUESTIONS).map((question) => (
              <li key={question}>
                <Link className="link" href={askHref(question)}>
                  {question}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}
