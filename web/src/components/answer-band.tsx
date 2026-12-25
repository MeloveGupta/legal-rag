"use client";

import { useEffect, useRef } from "react";

import { wordsOf, type Answer, type ProvisionPage } from "@/lib/law";
import { readable } from "@/lib/tables";

import { MissingChange } from "./missing-change";
import { usePrintStage } from "./use-print-stage";

const TIME = new Intl.DateTimeFormat("en-IN", {
  weekday: "long",
  hour: "numeric",
  minute: "2-digit",
});

/** The large words at the top of an answer that could not be given. */
function refusal({ status, answers_return_at: returns }: Answer) {
  if (status !== "limit_reached") return "The Acts here do not answer this.";
  const back = returns ? ` They return on ${TIME.format(new Date(returns))}.` : "";
  return `Today’s free AI answers have run out.${back}`;
}

/** Long claims are set smaller, so that the band stays about one screen tall. */
function sizeOf(words: string) {
  if (words.length <= 45)
    return "text-[clamp(2.75rem,8vw,7rem)] leading-[0.92] tracking-[-0.055em]";
  if (words.length <= 110)
    return "text-[clamp(2.1rem,4.6vw,4.25rem)] leading-none tracking-[-0.045em]";
  return "text-[clamp(1.75rem,3.2vw,2.9rem)] leading-[1.08] tracking-[-0.035em]";
}

function place(width: number, height: number) {
  const size = width < 700 ? width * 0.95 : Math.min(640, width * 0.48);
  const margin = Math.max(0, (width - 1384) / 2);
  return {
    x: width - size - margin + (width < 700 ? 40 : 0),
    y: Math.min(0, height - size * 1.15),
    width: size,
    height: size * 1.3,
  };
}

/**
 * The top of an answer. While the Acts are read, the print's ridges are the question. When the
 * answer arrives they become the law, and the quoted words lift out of it.
 */
export function AnswerBand({
  question,
  answer,
  pages = [],
  problem,
}: {
  question: string;
  answer?: Answer;
  pages?: ProvisionPage[];
  problem?: string;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const quoted = useRef<HTMLSpanElement>(null);
  const stage = usePrintStage(canvas, { place, seed: 21, text: `${question} ` });

  const claim = answer?.status === "answered" ? answer.claims[0] : undefined;
  const citation = claim?.citations[0];
  const headline = claim?.text ?? (answer && refusal(answer)) ?? problem;
  const waiting = !headline;

  useEffect(() => {
    stage.current?.search(waiting);
  }, [stage, waiting]);

  useEffect(() => {
    if (!citation || !quoted.current) return;
    const law = pages.map((page) => wordsOf(page.provision)).join(" ");
    const quote = quoted.current.textContent;
    // The letters fly only if the print can be made of the passage they came from.
    stage.current?.reveal(quoted.current, law.includes(quote) ? `${law} ` : `${quote} `);
  }, [stage, citation, pages]);

  return (
    <section data-band="blue" className="field-blue relative overflow-hidden">
      <canvas
        ref={canvas}
        aria-hidden
        className={`absolute inset-0 size-full text-[#6a5ce0] transition-opacity duration-500 ${headline && !citation ? "opacity-30" : ""}`}
      />
      <div className="wrap relative flex min-h-[30rem] flex-col gap-7 pt-10 pb-14">
        <h1 className="max-w-2xl text-xl font-medium">{question}</h1>
        <div role="status" className="mt-auto max-w-[62rem]">
          {waiting ? (
            <p className="text-[1.6rem] font-semibold tracking-[-0.03em]">
              Reading the Acts and checking each quote…
            </p>
          ) : (
            <p className={`arrive font-semibold text-balance ${sizeOf(headline)}`}>{headline}</p>
          )}
        </div>
        {citation && (
          <figure className="max-w-3xl">
            <blockquote className="text-[1.4rem] leading-snug font-semibold tracking-[-0.02em]">
              <span ref={quoted} className="opacity-0">
                {readable(citation.quote).replace(/\s+/g, " ").trim()}
              </span>
            </blockquote>
            <figcaption className="mt-3">
              {citation.act_title}, {citation.provision.label}. Matched word for word.
            </figcaption>
            <MissingChange>{citation.missing_change}</MissingChange>
          </figure>
        )}
      </div>
    </section>
  );
}
