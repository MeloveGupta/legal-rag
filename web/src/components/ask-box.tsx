"use client";

import Form from "next/form";
import type { KeyboardEvent } from "react";

export function AskBox({ question = "" }: { question?: string }) {
  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <>
      <Form action="/ask" className="flex flex-col border-2 border-ink bg-sheet sm:flex-row">
        <textarea
          id="question"
          name="q"
          aria-label="Your question about Indian law"
          placeholder="Type your question in plain words"
          className="field-sizing-content max-h-60 min-h-14 flex-1 resize-none px-4 pt-4 pb-2 text-xl leading-snug placeholder:text-muted"
          rows={1}
          minLength={3}
          maxLength={1000}
          required
          defaultValue={question}
          onKeyDown={submitOnEnter}
        />
        <button className="button m-1.5 min-h-12 px-8 text-lg">Ask</button>
      </Form>
      <p className="mt-2 text-[0.9375rem] text-muted">
        Questions are saved with their answers, so leave out names and private details.
      </p>
    </>
  );
}
