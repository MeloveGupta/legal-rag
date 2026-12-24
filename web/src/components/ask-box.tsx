"use client";

import Form from "next/form";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { WELL_KNOWN_ACTS } from "@/lib/site";

import { Arrow } from "./arrow";

const NARROW =
  "flex min-h-11 min-w-0 items-center gap-2 rounded-full bg-[#f1effa] px-4 text-base max-sm:px-3";

/**
 * The question, and two quieter ways to narrow it. Without a question the homepage plays its
 * example, so ``onEmpty`` takes the place of the browser's complaint about an empty box.
 */
export function AskBox({ label, onEmpty, start = false }: Props) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState("");

  // A blinking cursor says "type here". On a touch screen it would only raise the keyboard.
  useEffect(() => {
    if (start && matchMedia("(hover: hover) and (pointer: fine)").matches)
      box.current?.focus({ preventScroll: true });
  }, [start]);

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <div className="w-full max-w-[46rem]">
      <Form
        action="/ask"
        className="question"
        onSubmit={(event) => {
          if (text.trim() || !onEmpty) return;
          event.preventDefault();
          onEmpty();
        }}
      >
        <label htmlFor="question" className="label block cursor-text px-6 pt-5 max-sm:px-5">
          {label}
        </label>
        <textarea
          ref={box}
          id="question"
          name="q"
          placeholder="For example, how long does an office have to answer my RTI request?"
          className="field-sizing-content block max-h-60 min-h-24 w-full resize-none px-6 pt-2 pb-3 text-xl leading-snug max-sm:px-5"
          rows={2}
          minLength={3}
          maxLength={800}
          required={!onEmpty}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={submitOnEnter}
        />
        <div className="flex flex-wrap items-center gap-2 p-3">
          <label className={`${NARROW} max-sm:flex-1`}>
            <span className="sr-only">When it happened</span>
            <select name="when" className="h-11 w-full min-w-0">
              <option value="now">Today’s law</option>
              <option value="old">A crime before July 2024</option>
            </select>
          </label>
          <label className={`${NARROW} max-sm:flex-1 sm:w-40`}>
            <span className="sr-only">Which Act, if you know it</span>
            <input
              name="law"
              list="well-known-acts"
              placeholder="Any Act"
              maxLength={120}
              className="h-11 w-full min-w-0"
            />
          </label>
          <datalist id="well-known-acts">
            {WELL_KNOWN_ACTS.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          <button className="button px-9 text-xl max-sm:w-full sm:ml-auto">
            Ask <Arrow />
          </button>
        </div>
        <p className="px-6 pb-4 text-[0.9375rem] leading-snug text-[#5b5870] max-sm:px-5">
          Questions are saved with their answers, so leave out names and private details.
        </p>
      </Form>
    </div>
  );
}

type Props = {
  label: string;
  onEmpty?: () => void;
  /** Whether asking is what the page is for, so that the cursor starts in the box. */
  start?: boolean;
};
