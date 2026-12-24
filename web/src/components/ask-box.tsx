"use client";

import Form from "next/form";
import { useState, type KeyboardEvent } from "react";

import { WELL_KNOWN_ACTS } from "@/lib/site";

import { Arrow } from "./arrow";

const LABEL = "text-sm leading-tight font-bold";

/**
 * The question, and two ways to narrow it. Without a question the homepage plays its example, so
 * ``onEmpty`` takes the place of the browser's complaint about an empty box.
 */
export function AskBox({ question = "", onEmpty }: { question?: string; onEmpty?: () => void }) {
  const [text, setText] = useState(question);

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <div>
      <Form
        action="/ask"
        className="bar flex-wrap"
        onSubmit={(event) => {
          if (text.trim() || !onEmpty) return;
          event.preventDefault();
          onEmpty();
        }}
      >
        <div className="flex min-h-16 min-w-0 flex-[1_1_24rem] flex-col justify-center px-5 max-sm:basis-full">
          <label htmlFor="question" className={LABEL}>
            What happened?
          </label>
          <textarea
            id="question"
            name="q"
            placeholder="An office won’t answer my RTI request"
            className="field-sizing-content max-h-40 w-full resize-none text-lg leading-snug"
            rows={1}
            minLength={3}
            maxLength={800}
            required={!onEmpty}
            value={text}
            onChange={(event) => setText(event.target.value)}
            onKeyDown={submitOnEnter}
          />
        </div>
        <div className="flex min-h-14 min-w-0 flex-col justify-center border-[#dedce8] px-5 max-sm:flex-1 sm:border-l">
          <label htmlFor="when" className={LABEL}>
            When?
          </label>
          <select id="when" name="when" className="-ml-1 h-7 max-w-full text-base">
            <option value="now">Today’s law</option>
            <option value="old">A crime before July 2024</option>
          </select>
        </div>
        <div className="flex min-h-14 min-w-0 flex-col justify-center border-[#dedce8] px-5 max-sm:flex-1 sm:w-48 sm:border-l">
          <label htmlFor="law" className={LABEL}>
            Which law?
          </label>
          <input
            id="law"
            name="law"
            list="well-known-acts"
            placeholder="Any Act"
            maxLength={120}
            className="h-7 w-full text-base"
          />
          <datalist id="well-known-acts">
            {WELL_KNOWN_ACTS.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
        </div>
        <button className="button min-h-16 px-7 max-sm:w-full">
          Find the line <Arrow />
        </button>
      </Form>
      <p className="mt-3 pl-6 text-base">
        Questions are saved with their answers, so leave out names and private details.
      </p>
    </div>
  );
}
