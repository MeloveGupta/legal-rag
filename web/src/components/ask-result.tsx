"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { browserApi } from "@/api/browser";
import { keepSlashes } from "@/api/paths";
import { citedPages, lawHref, type Answer, type ProvisionPage } from "@/lib/law";

import { AnswerTrace } from "./answer-trace";
import { AnswerWithSources, SectionSheets } from "./answer-with-sources";

type Result = { answer: Answer; pages: ProvisionPage[] };
class AskError extends Error {}

/** Answers from this visit. Free answers are few, so going back must not ask again. */
const asked = new Map<string, Promise<Result>>();

function askOnce(question: string) {
  let result = asked.get(question);
  if (!result) {
    result = ask(question);
    asked.set(question, result);
    result.catch(() => asked.delete(question));
  }
  return result;
}

async function ask(question: string): Promise<Result> {
  const { data: answer, response } = await browserApi.POST("/api/v1/ask", { body: { question } });
  if (response.status === 503) throw new AskError("AI answers are not switched on yet.");
  if (response.status === 429) {
    throw new AskError("You are asking faster than this free site allows. Wait a minute and try again.");
  }
  if (response.status === 422) {
    throw new AskError("Please ask in at least 3 and at most 1,000 characters.");
  }
  if (!answer) throw new Error(`Asking failed with status ${response.status}.`);
  return { answer, pages: await citedPages(answer, getPage) };
}

async function getPage(id: string) {
  const { data, response } = await browserApi.GET("/api/v1/provisions/{provision_id}", {
    params: { path: { provision_id: id } },
    pathSerializer: keepSlashes,
  });
  if (!data && response.status !== 404) throw new Error(`${id} did not load.`);
  return data ?? null;
}

export function AskResult({ question }: { question: string }) {
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState<string>();
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    askOnce(question).then(
      (found) => current && setResult(found),
      (reason: unknown) =>
        current &&
        setError(
          reason instanceof AskError
            ? reason.message
            : "The answer did not arrive. Check your connection and try again.",
        ),
    );
    return () => {
      current = false;
    };
  }, [question, attempt]);

  function retry() {
    setError(undefined);
    setAttempt(attempt + 1);
  }

  return (
    <div className="mt-10">
      <p role="status" className={result || error ? "sr-only" : "text-xl"}>
        {result ? "The answer is ready." : !error && "Reading the Acts and checking each quote…"}
      </p>
      {error && (
        <div role="alert">
          <p className="text-xl">{error}</p>
          <p className="mt-5 flex flex-wrap items-center gap-6">
            <button type="button" className="button" onClick={retry}>
              Try again
            </button>
            <Link className="link" href="/acts">
              Read the Acts instead
            </Link>
          </p>
        </div>
      )}
      {result && <AnswerView {...result} />}
    </div>
  );
}

function AnswerView({ answer, pages }: Result) {
  return (
    <div className="space-y-14">
      {answer.status === "answered" ? (
        <>
          <AnswerWithSources answer={answer} pages={pages} />
          <Related answer={answer} />
        </>
      ) : (
        <Unanswered answer={answer} pages={pages} />
      )}
      <AnswerTrace trace={answer.trace} />
    </div>
  );
}

const TIME = new Intl.DateTimeFormat("en-IN", { weekday: "long", hour: "numeric", minute: "2-digit" });

function Unanswered({ answer, pages }: Result) {
  const limited = answer.status === "limit_reached";
  const returns = answer.answers_return_at;
  return (
    <div className="grid gap-x-24 gap-y-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div>
        <h2 className="subtitle">
          {limited ? "Today’s free AI answers have run out" : "The Acts here do not answer this"}
        </h2>
        <p className="mt-4 text-lg">
          {limited
            ? `${returns ? `They return on ${TIME.format(new Date(returns))}. ` : ""}Search still works, and it found the text shown here for your question.`
            : "Pramaan answers only when it can quote the law. These are the closest sections it found. They may be about something else."}
        </p>
      </div>
      {pages.length > 0 && (
        <div>
          <SectionSheets pages={pages} />
        </div>
      )}
    </div>
  );
}

function Related({ answer }: { answer: Answer }) {
  if (answer.related.length === 0) return null;
  return (
    <section>
      <h2 className="subtitle">Related sections</h2>
      <ul className="mt-4 flex flex-wrap gap-x-10 gap-y-2 text-lg">
        {answer.related.map((provision) => (
          <li key={provision.id}>
            <Link className="link" href={lawHref(provision.id)}>
              {provision.label}
            </Link>{" "}
            {provision.heading}
          </li>
        ))}
      </ul>
    </section>
  );
}
