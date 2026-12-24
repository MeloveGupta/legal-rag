import { useEffect, useRef, type RefObject } from "react";

import { PrintStage } from "@/lib/print-stage";

type Options = ConstructorParameters<typeof PrintStage>[1];

/** A print stage for as long as the canvas is on the page. Its first options are the ones used. */
export function usePrintStage(canvas: RefObject<HTMLCanvasElement | null>, options: Options) {
  const stage = useRef<PrintStage>(null);
  const first = useRef(options);

  useEffect(() => {
    if (!canvas.current) return;
    const created = new PrintStage(canvas.current, first.current);
    stage.current = created;
    return () => {
      created.destroy();
      stage.current = null;
    };
  }, [canvas]);

  return stage;
}
