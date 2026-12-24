import { ImageResponse } from "next/og";

export const alt = "Pramaan: ask about Indian law and see the exact words behind the answer";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        background: "#d3e5d3",
        color: "#10211a",
        padding: 72,
      }}
    >
      <div style={{ fontSize: 44 }}>Pramaan</div>
      <div style={{ display: "flex", flexDirection: "column", fontSize: 82, lineHeight: 1.15 }}>
        <span>Ask about Indian law</span>
        <div style={{ display: "flex" }}>
          <span>and see the&nbsp;</span>
          <span style={{ background: "#ffe552", borderBottom: "6px solid #b9102b" }}>
            exact words
          </span>
        </div>
      </div>
    </div>,
    size,
  );
}
