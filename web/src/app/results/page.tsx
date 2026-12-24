import type { Metadata } from "next";

import { PageIntro } from "@/components/page-intro";
import { REPOSITORY } from "@/lib/site";

export const metadata: Metadata = {
  title: "Results",
  description: "How Pramaan's answers are tested, and what the tests found.",
};

const MEASURES = [
  ["Did search find the right section?", "The right section is among the first five found."],
  ["Is the answer correct?", "It agrees with an answer checked against the Act."],
  ["Does each claim follow from its quote?", "A real quote can still be used to support the wrong claim."],
  ["Does it refuse when it should?", "And does it answer when it should, instead of refusing too often?"],
  ["Can free hosting carry it?", "The delay and the share of the daily allowance that each answer uses."],
];

export default function ResultsPage() {
  return (
    <>
      <PageIntro title="The tests have not been run yet">
        <p>
          Version 2 is still being built, so there are no scores to show. They will appear here
          once the real Acts and search are in place, with the failures as well as the successes.
        </p>
      </PageIntro>
      <div className="wrap grid gap-x-24 gap-y-14 lg:grid-cols-[minmax(0,6fr)_minmax(0,5fr)]">
        <section className="bg-sheet p-5 sm:p-10">
          <h2 className="subtitle">What will be measured</h2>
          <dl className="mt-4">
            {MEASURES.map(([question, detail]) => (
              <div key={question} className="border-t border-rule py-4 first:border-0">
                <dt className="text-lg font-semibold">{question}</dt>
                <dd>{detail}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section>
          <h2 className="subtitle">How the test stays fair</h2>
          <div className="mt-4 space-y-4 text-lg">
            <p>
              About 400 questions are being written from the text of the Acts, each tagged with the
              sections that answer it. At least 80 have no answer in the Acts and should be refused.
            </p>
            <p>
              Half the questions are used while tuning. The other half stay untouched until the end,
              and only those produce the published scores.
            </p>
            <p>
              An AI model grades the answers. A person grades about 60 of the same ones, and this
              page will say how often the two agree.
            </p>
            <p>
              Each part of the search is also tested alone, to show what it adds. The reasons behind
              each choice are{" "}
              <a className="link" href={`${REPOSITORY}/tree/main/docs/decisions`}>
                written down in the repository
              </a>
              .
            </p>
          </div>
        </section>
      </div>
    </>
  );
}
