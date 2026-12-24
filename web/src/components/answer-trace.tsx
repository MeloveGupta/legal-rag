import Link from "next/link";

import { lawHref, type Answer } from "@/lib/law";

const STAGES: Record<string, string> = {
  understand: "Understand the question",
  search: "Search the Acts",
  rerank: "Rank what was found",
  write: "Write the answer",
  check: "Check every quote",
};

const FOUND_BY: Record<Answer["trace"]["candidates"][number]["found_by"][number], string> = {
  direct: "named in the question",
  mapping: "the old or new version of a section named in the question",
  keyword: "matching words",
  vector: "similar meaning",
  cross_reference: "mentioned by another section",
};

const seconds = (ms: number) => (ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`);

/** What happened between the question and the answer. */
export function AnswerTrace({ trace }: Pick<Answer, "trace">) {
  const total = trace.stages.reduce((sum, stage) => sum + stage.milliseconds, 0);
  return (
    <details className="group border-y-2 border-ink">
      <summary className="flex flex-wrap items-baseline justify-between gap-x-6 py-4">
        <h2 className="subtitle">How this was answered</h2>
        <span className="link">
          <span className="group-open:hidden">Show the steps</span>
          <span className="hidden group-open:inline">Hide the steps</span>
        </span>
      </summary>
      <div className="grid gap-x-16 gap-y-10 pt-4 pb-10 lg:grid-cols-2">
        <section>
          <h3 className="text-lg font-semibold">What was searched for</h3>
          <ul className="mt-2 list-disc pl-5">
            {trace.understood_as.map((part) => (
              <li key={part}>{part}</li>
            ))}
          </ul>
          <h3 className="mt-8 text-lg font-semibold">
            Where the time went, {seconds(total)} in all
          </h3>
          <ol className="mt-2 space-y-2">
            {trace.stages.map((stage) => (
              <li key={stage.name}>
                <div className="flex justify-between gap-4">
                  <span>{STAGES[stage.name] ?? stage.name}</span>
                  <span className="tabular-nums">{seconds(stage.milliseconds)}</span>
                </div>
                <div
                  className="h-1.5 min-w-px bg-ink"
                  style={{ width: `${(100 * stage.milliseconds) / Math.max(total, 1)}%` }}
                />
              </li>
            ))}
          </ol>
        </section>
        <section>
          <h3 className="text-lg font-semibold">Sections it considered</h3>
          <ul className="mt-2 divide-y divide-rule">
            {trace.candidates.map(({ provision, found_by, score, used }) => (
              <li key={provision.id} className="flex justify-between gap-4 py-3">
                <div>
                  <Link className="link font-semibold" href={lawHref(provision.id)}>
                    {provision.label}
                  </Link>{" "}
                  {provision.heading}
                  <p className="text-muted">
                    Found by {found_by.map((way) => FOUND_BY[way]).join(" and ")}
                  </p>
                </div>
                <p className="shrink-0 text-right">
                  <span className="tabular-nums">Score {score.toFixed(2)}</span>
                  <br />
                  <span className={used ? "font-semibold" : "text-muted"}>
                    {used ? "Used" : "Not used"}
                  </span>
                </p>
              </li>
            ))}
          </ul>
          <p className="mt-6">
            {trace.model ? `Written by ${trace.model}. ` : "No AI model wrote anything here. "}
            {trace.claims_dropped > 0 &&
              `${trace.claims_dropped} ${trace.claims_dropped === 1 ? "claim was" : "claims were"} removed because the quote was not in the Act. `}
            {trace.from_cache && "This answer was saved from an earlier visit."}
          </p>
        </section>
      </div>
    </details>
  );
}
