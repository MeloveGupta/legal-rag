import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { ImageResponse } from "next/og";

import { makePrint } from "@/lib/print";

export const alt = "Pramaan means proof. Ask about Indian law and see the exact words.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const PRINT = { seed: 21, kind: "whorl", width: 620, height: 800, gap: 13 } as const;

export default async function OpenGraphImage() {
  const font = await readFile(join(process.cwd(), "src/assets/host-grotesk-600.ttf"));
  const ridges = makePrint(PRINT).ridges.map(
    (ridge) => `M${ridge.map((point) => point.join(" ")).join("L")}`,
  );
  const print = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${PRINT.width} ${PRINT.height}"><path d="${ridges.join("")}" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round"/></svg>`;

  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        background: "#23149e",
        color: "#fff",
        padding: "56px 68px 64px",
        fontFamily: "Host Grotesk",
      }}
    >
      { }
      <img
        alt=""
        src={`data:image/svg+xml;base64,${Buffer.from(print).toString("base64")}`}
        width={PRINT.width}
        height={PRINT.height}
        style={{ position: "absolute", right: -40, top: 40 }}
      />
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          fontSize: 128,
          lineHeight: 0.98,
          letterSpacing: "-0.045em",
        }}
      >
        <span>Pramaan</span>
        <span>means</span>
        <span>proof.</span>
      </div>
      <div style={{ display: "flex", width: 460, fontSize: 34, lineHeight: 1.25 }}>
        Ask about Indian law and see the exact words.
      </div>
    </div>,
    { ...size, fonts: [{ name: "Host Grotesk", data: font, weight: 600 }] },
  );
}
