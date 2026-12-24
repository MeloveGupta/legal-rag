import type { Metadata } from "next";
import Link from "next/link";

import { PageIntro } from "@/components/page-intro";
import { MAKER, REPOSITORY } from "@/lib/site";

export const metadata: Metadata = {
  title: "About",
  description: "How Pramaan turns a question into a checked answer, and what it cannot do.",
};

const STEPS = [
  [
    "Read the question",
    "It is split into parts. If it names a section, such as “BNS 103”, that section is fetched directly.",
  ],
  [
    "Search the Acts",
    "Acts are stored as chapters, sections, sub-sections and provisos, so search finds whole provisions and not scraps of a page.",
  ],
  [
    "Decide whether the law covers it",
    "If nothing found is close enough, Pramaan stops here and says so.",
  ],
  [
    "Write the answer as claims",
    "An AI model writes short statements. Each one must name a provision and quote it.",
  ],
  [
    "Check every quote",
    "Ordinary code looks for each quote, word for word, in the provision it names. A claim whose quote is not there is removed.",
  ],
];

export default function AboutPage() {
  return (
    <>
      <PageIntro title="Pramaan means proof">
        <p>
          AI models can invent a convincing legal citation. Pramaan lets a model write the answer,
          but never lets it vouch for its own quotes.
        </p>
        <p className="mt-5 font-semibold">
          Made by{" "}
          <a className="link" href={MAKER.url}>
            {MAKER.name}
          </a>
        </p>
      </PageIntro>
      <section className="field-blue">
        <div className="wrap py-20">
          <h2 className="title">From question to answer</h2>
          <ol className="mt-12">
            {STEPS.map(([step, detail]) => (
              <li
                key={step}
                className="grid gap-x-16 gap-y-1 border-t border-white/30 py-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]"
              >
                <h3 className="subtitle">{step}</h3>
                <p className="text-xl">{detail}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>
      <div className="wrap grid gap-x-24 gap-y-12 pt-20 lg:grid-cols-2">
        <section>
          <h2 className="subtitle">What it cannot do</h2>
          <ul className="mt-4 list-disc space-y-3 pl-5">
            <li>It gives information, not legal advice, and it does not know your case.</li>
            <li>
              The check proves that a quote is real. It cannot prove that the claim follows from it,
              so read the section too. The{" "}
              <Link className="link" href="/results">
                results page
              </Link>{" "}
              will show how often that goes wrong.
            </li>
            <li>
              It covers central Acts. State Acts, rules and court judgments are not here, and a
              judgment can change how a section is applied.
            </li>
            <li>
              An Act may have been amended since its text was downloaded. Every section shows that
              date.
            </li>
          </ul>
        </section>
        <section>
          <h2 className="subtitle">What happens to your question</h2>
          <div className="mt-4 space-y-4">
            <p>
              Your question goes to a hosted AI service, which writes the answer. The question and
              its answer are saved, so that asking the same thing again costs nothing. Please leave
              out names and private details.
            </p>
            <p>
              Each visitor gets a set number of new answers a day. To count them, Pramaan keeps a
              scrambled form of your network address that changes daily, never the address itself.
            </p>
          </div>
        </section>
        <section>
          <h2 className="subtitle">How it is built</h2>
          <ul className="mt-4 list-disc space-y-3 pl-5">
            <li>Python and FastAPI, with no AI framework, so every step can be read and tested.</li>
            <li>Postgres holds the Acts.</li>
            <li>
              This site is built with Next.js, and takes its types from the API’s own description.
            </li>
            <li>
              Code compares each Act with its printed contents list, so a lost section is caught.
            </li>
          </ul>
          <p className="mt-6">
            <a className="link" href={REPOSITORY}>
              Read the code
            </a>{" "}
            or{" "}
            <a className="link" href={`${REPOSITORY}/tree/main/docs/decisions`}>
              the reasons behind it
            </a>
            .
          </p>
        </section>
      </div>
    </>
  );
}
