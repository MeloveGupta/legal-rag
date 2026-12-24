"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import { RTI_SECTION_7 } from "@/content/rti-section-7";

import { AskBox } from "./ask-box";
import { usePrintStage } from "./use-print-stage";

function place(width: number, height: number) {
  if (width < 700) {
    const size = width * 1.06;
    return { x: width * 0.06, y: height * 0.4, width: size, height: size * 1.3 };
  }
  const size = Math.min(760, width * 0.54);
  const margin = Math.max(24, (width - 1384) / 2 + 22);
  return { x: width - size - margin, y: 0, width: size, height: size * 1.3 };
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
      className="relative overflow-hidden"
      onPointerMove={(event) => stage.current?.point(event)}
      onPointerLeave={() => stage.current?.point()}
    >
      <canvas ref={canvas} aria-hidden className="absolute inset-0 size-full text-ink" />
      <div className="wrap relative flex min-h-[54rem] flex-col justify-between gap-10 pt-6 pb-10 sm:pt-14">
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
            <div className="flex flex-col items-start gap-6 max-sm:gap-4">
              <h1 className="display">
                Pramaan
                <br />
                means
                <br />
                proof.
              </h1>
              <p className="mt-4 max-w-[24rem] text-[1.3rem] leading-snug max-sm:mt-3 max-sm:max-w-[19rem] max-sm:text-lg">
                Ask about Indian law. Every answer shows you the exact line it came from.
              </p>
              <button
                type="button"
                className="link min-h-11 font-semibold text-ink"
                onClick={() => setPlaying(true)}
              >
                Watch it find one
              </button>
            </div>
            <div className="max-w-[72rem]">
              <AskBox onEmpty={() => setPlaying(true)} />
            </div>
          </>
        )}
      </div>
    </section>
  );
}
