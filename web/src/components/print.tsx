"use client";

import { useEffect, useRef } from "react";

import { inkPrint, makePrint, type PrintKind } from "@/lib/print";

const WIDTH = 420;
const HEIGHT = 546;

/** Prints waiting to be drawn, one a frame, so that a wall of them never holds up scrolling. */
const waiting = new Set<() => void>();
let frame = 0;

function drawNext() {
  const [draw] = waiting;
  if (draw) {
    waiting.delete(draw);
    draw();
  }
  frame = waiting.size > 0 ? requestAnimationFrame(drawNext) : 0;
}

function drawSoon(draw: () => void) {
  waiting.add(draw);
  frame ||= requestAnimationFrame(drawNext);
}

type Props = {
  seed: number;
  kind: PrintKind;
  gap: number;
  half?: "left" | "right";
  className?: string;
};

/** A decorative print in the current text colour, drawn when it comes into view. */
export function Print({ seed, kind, gap, half, className = "" }: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const draw = () => {
      const context = canvas.getContext("2d");
      if (!context || canvas.clientWidth === 0) return;
      const scale =
        (canvas.clientWidth / (half ? WIDTH / 2 : WIDTH)) * Math.min(2, devicePixelRatio);
      canvas.width = (half ? WIDTH / 2 : WIDTH) * scale;
      canvas.height = HEIGHT * scale;
      context.setTransform(scale, 0, 0, scale, half === "right" ? -canvas.width : 0, 0);
      const print = makePrint({ seed, kind, gap, width: WIDTH, height: HEIGHT });
      inkPrint(context, print, getComputedStyle(canvas).color);
    };
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        drawSoon(draw);
      },
      { rootMargin: "300px" },
    );
    seen.observe(canvas);
    const dark = matchMedia("(prefers-color-scheme: dark)");
    const redraw = () => drawSoon(draw);
    dark.addEventListener("change", redraw);
    return () => {
      seen.disconnect();
      waiting.delete(draw);
      dark.removeEventListener("change", redraw);
    };
  }, [seed, kind, gap, half]);

  return (
    <canvas
      ref={ref}
      aria-hidden
      className={`block ${half ? "aspect-[210/546]" : "aspect-[420/546]"} ${className}`}
    />
  );
}

/** Two halves of prints side by side. They line up only when both come from the same one. */
export function SplitPrint({
  left,
  right = left,
  gap = 10,
  leftClass = "",
  rightClass = "",
  className = "",
}: {
  left: { seed: number; kind: PrintKind };
  right?: { seed: number; kind: PrintKind };
  gap?: number;
  leftClass?: string;
  rightClass?: string;
  className?: string;
}) {
  return (
    <div className={`flex gap-[4%] ${className}`}>
      <Print {...left} gap={gap} half="left" className={`w-[48%] ${leftClass}`} />
      <Print {...right} gap={gap} half="right" className={`w-[48%] ${rightClass}`} />
    </div>
  );
}
