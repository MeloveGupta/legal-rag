"use client";

import { useState, type SubmitEvent } from "react";

import { browserApi } from "@/api/browser";
import type { components } from "@/api/schema";

type Answer = components["schemas"]["Answer"];

const FAILED = "Something went wrong. Please try again.";

export function Ask({ examples }: { examples: string[] }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<Answer>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function ask(text: string) {
    setBusy(true);
    setError(undefined);
    setAnswer(undefined);
    try {
      const { data, response } = await browserApi.POST("/api/v1/ask", {
        body: { question: text },
      });
      if (data) setAnswer(data);
      else setError(response.status === 503 ? "Answers are not available yet." : FAILED);
    } catch {
      setError(FAILED);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: SubmitEvent) {
    event.preventDefault();
    void ask(question);
  }

  return (
    <section aria-label="Ask a question" className="space-y-4">
      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label="Your question"
          className="min-w-0 flex-1 rounded border px-3 py-2"
          minLength={3}
          maxLength={1000}
          required
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
        />
        <button className="rounded border px-4 py-2" disabled={busy}>
          Ask
        </button>
      </form>
      <ul className="space-y-1 text-sm">
        {examples.map((example) => (
          <li key={example}>
            <button
              type="button"
              className="text-left underline"
              disabled={busy}
              onClick={() => {
                setQuestion(example);
                void ask(example);
              }}
            >
              {example}
            </button>
          </li>
        ))}
      </ul>
      <div aria-live="polite">
        {busy && <p>Looking it up…</p>}
        {error && <p>{error}</p>}
        {answer && <AnswerView answer={answer} />}
      </div>
    </section>
  );
}

function AnswerView({ answer }: { answer: Answer }) {
  return (
    <div className="space-y-4">
      <AnswerBody answer={answer} />
      {answer.related.length > 0 && (
        <div className="text-sm">
          <p>Related sections</p>
          <ul>
            {answer.related.map((provision) => (
              <li key={provision.id}>
                {provision.label} {provision.heading}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function AnswerBody({ answer }: { answer: Answer }) {
  if (answer.status === "not_covered") {
    return <p>The Acts loaded here do not answer this question.</p>;
  }
  if (answer.status === "limit_reached") {
    return <p>Today&apos;s free AI answers have run out.</p>;
  }
  return (
    <ol className="space-y-4">
      {answer.claims.map((claim) => (
        <li key={claim.text}>
          <p>{claim.text}</p>
          {claim.citations.map((citation) => (
            <blockquote key={citation.provision.id} className="mt-1 border-l-2 pl-3 text-sm">
              “{citation.quote}” <cite>{citation.provision.label}</cite>
            </blockquote>
          ))}
        </li>
      ))}
    </ol>
  );
}
