import Link from "next/link";
import { Suspense } from "react";

import { getActs, getStats } from "@/api/law";
import { Arrow } from "@/components/arrow";
import { HomeHero } from "@/components/home-hero";
import { SplitPrint } from "@/components/print";
import { Situations } from "@/components/situations";
import { RTI_SECTION_7 } from "@/content/rti-section-7";
import { askHref, exampleSection } from "@/lib/law";
import { SAMPLE_QUESTIONS } from "@/lib/site";

const WHORL = { seed: 21, kind: "whorl" } as const;
const ARCH = { seed: 5, kind: "arch" } as const;
const DOUBLE = { seed: 31, kind: "double" } as const;

export default function Home() {
  return (
    <>
      <HomeHero
        more={
          <a href={RTI_SECTION_7.pdf} className="button">
            Read it in the official PDF <Arrow />
          </a>
        }
      />
      <section className="wrap flex flex-col gap-10 pt-16 pb-24 sm:pt-20 sm:pb-32">
        <div className="flex flex-col gap-4">
          <h2 className="title">Start with what happened</h2>
          <Suspense>
            <SampleQuestions />
          </Suspense>
        </div>
        <Situations />
      </section>
      <section className="field-blue">
        <div className="wrap flex flex-col gap-16 py-24 sm:py-32">
          <h2 className="title max-w-5xl">If the words don’t match the Act, you never see them.</h2>
          <div className="grid gap-x-16 gap-y-14 lg:grid-cols-2">
            <div className="flex flex-wrap items-end gap-7">
              <SplitPrint left={WHORL} className="w-64" />
              <div className="flex-[1_1_13rem]">
                <h3 className="subtitle">Match</h3>
                <p className="mt-2 text-print">
                  The quote is in the Act, word for word. You see it with its section.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-end gap-7">
              <SplitPrint left={WHORL} right={ARCH} className="w-64 opacity-45" />
              <div className="flex-[1_1_13rem]">
                <h3 className="subtitle">No match</h3>
                <p className="mt-2 text-print">
                  The words are not there, so the statement is removed. If nothing is left, Pramaan
                  says that the Acts do not answer you.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>
      <section className="wrap flex flex-wrap items-center justify-between gap-12 py-24 sm:py-32">
        <div className="flex flex-[1_1_28rem] flex-col items-start gap-7">
          <h2 className="title">
            Old number in.
            <br />
            New number out.
          </h2>
          <p className="max-w-md text-xl">
            India replaced its criminal codes on 1 July 2024. See which section took over from an
            old one, and what changed.
          </p>
          <Suspense
            fallback={
              <Link href="/old-to-new" className="button bg-text text-paper">
                Look up a section <Arrow />
              </Link>
            }
          >
            <Lookup />
          </Suspense>
        </div>
        <div className="flex-[0_1_33rem]">
          <SplitPrint left={DOUBLE} leftClass="text-[#a9a6b8]" rightClass="text-[#e8401f]" />
          <p className="mt-4 flex justify-between text-[clamp(1.75rem,3.2vw,2.75rem)] font-semibold tracking-[-0.045em]">
            <span className="text-muted">IPC 420</span>
            <span className="text-alert">BNS 318(4)</span>
          </p>
        </div>
      </section>
      <section className="wrap border-t border-rule pt-14">
        <Suspense fallback={<p className="text-xl">Counting the Acts…</p>}>
          <Library />
        </Suspense>
      </section>
    </>
  );
}

/** While the Acts are invented, only these questions have answers. */
async function SampleQuestions() {
  const stats = await getStats();
  if (stats.data !== "sample") return null;
  return (
    <p>
      The real Acts are not loaded yet, so these will not find an answer today. To see one, ask the
      sample:{" "}
      <Link className="link" href={askHref(SAMPLE_QUESTIONS.answered)}>
        {SAMPLE_QUESTIONS.answered}
      </Link>
    </p>
  );
}

async function Lookup() {
  const acts = await getActs();
  const example = exampleSection(acts.find((act) => act.status === "repealed"));
  return (
    <Link
      href={`/old-to-new?q=${encodeURIComponent(example)}`}
      className="button bg-text text-paper"
    >
      Look up {example} <Arrow />
    </Link>
  );
}

async function Library() {
  const stats = await getStats();
  const count = new Intl.NumberFormat("en-IN");
  return (
    <div className="flex flex-wrap items-center justify-between gap-6">
      <p className="subtitle max-w-3xl">
        {count.format(stats.acts)} Acts and {count.format(stats.units)} sections, articles and
        rules, each linked to its official PDF.
      </p>
      <Link href="/acts" className="button">
        Browse the Acts <Arrow />
      </Link>
    </div>
  );
}
