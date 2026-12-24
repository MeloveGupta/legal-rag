"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { RTI_SECTION_7 } from "@/content/rti-section-7";

import { AskBox } from "./ask-box";
import { usePrintStage } from "./use-print-stage";

const GAP = 24;

/** The whole print, always: beside the question on a wide screen, and under it on a narrow one. */
function place(width: number, height: number) {
  if (width < 1024) {
    const size = Math.min(width * 0.94, 440);
    return { x: (width - size) / 2, y: height - size * 1.3 - GAP, width: size, height: size * 1.3 };
  }
  const size = Math.min(width * 0.54, (height - GAP * 1.5) / 1.3);
  const margin = Math.max(GAP, (width - 1384) / 2 + 22);
  return { x: width - size - margin, y: GAP / 2, width: size, height: size * 1.3 };
}

/** The question box over a print made of the law. An empty question plays a worked example. */
export function HomeHero({ more }: { more: ReactNode }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const line = useRef<HTMLHeadingElement>(null);
  const again = useRef<HTMLButtonElement>(null);
  const [playing, setPlaying] = useState(false);
  const stage = usePrintStage(canvas, { place, seed: 21, text: RTI_SECTION_7.text });

  useEffect(() => {
    if (!playing || !line.current) return;
    const current = stage.current;
    current?.reveal(line.current);
    again.current?.focus({ preventScroll: true });
    return () => current?.reset();
  }, [playing, stage]);

  return (
    <section
      data-home
      className="relative overflow-hidden"
      onPointerMove={(event) => stage.current?.point(event)}
      onPointerLeave={() => stage.current?.point()}
    >
      <canvas ref={canvas} aria-hidden className="absolute inset-0 size-full text-ink" />
      <div className="wrap relative flex flex-col pt-6 pb-[21rem] sm:pt-10 sm:pb-[27rem] lg:min-h-[clamp(40rem,100svh-var(--header),64rem)] lg:justify-center lg:py-6">
        {playing ? (
          <div className="my-auto flex flex-col items-start gap-7">
            <p className="arrive font-semibold text-ink [animation-delay:2.5s]">
              {RTI_SECTION_7.label}
            </p>
            <h1
              ref={line}
              className="max-w-[66rem] text-[clamp(2.75rem,7.6vw,6.75rem)] leading-[0.98] font-semibold tracking-[-0.04em] text-ink opacity-0"
            >
              {RTI_SECTION_7.answer}
            </h1>
            <p className="arrive max-w-2xl text-[1.4rem] leading-snug [animation-delay:2.75s]">
              A government office has 30 days to give you the information or refuse it. If it stays
              silent, the law counts that as a refusal.
            </p>
            <div className="arrive flex flex-wrap gap-3 [animation-delay:3s]">
              {more}
              <button
                ref={again}
                type="button"
                className="button bg-tint text-ink"
                onClick={() => setPlaying(false)}
              >
                Ask your own question
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="flex flex-col items-start gap-7 max-sm:gap-5">
              <h1 className="display">
                Pramaan
                <br />
                means proof.
              </h1>
              <p className="max-w-[30rem] text-[1.3rem] lg:max-xl:max-w-[24rem] leading-snug max-sm:text-lg">
                Ask about Indian law. Every answer shows you the exact line it came from.
              </p>
              <AskBox label="Type your question" start onEmpty={() => setPlaying(true)} />
              <button
                type="button"
                className="link min-h-11 font-semibold text-ink max-lg:rounded-full max-lg:bg-paper max-lg:px-5"
                onClick={() => setPlaying(true)}
              >
                Watch it find an answer
              </button>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
