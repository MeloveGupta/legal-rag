import {
  isContainer,
  printedNumber,
  PROVISION_STATUS,
  type Citation,
  type ProvisionNode,
} from "@/lib/law";
import { headerRows, readScheduleText, readTable, type Cell } from "@/lib/tables";

import { MissingChange } from "./missing-change";

/** A quoted stretch of a provision's text, and the claim that relies on it. */
export type Quote = Pick<Citation, "start" | "end"> & { provisionId: string; claim: number };

type Shared = {
  quotes?: Quote[];
  activeClaim?: number;
  /** The provision a link pointed at, picked out from the section around it. */
  target?: string;
  /** The warning already given for the provision around this one, so that it is not repeated. */
  warned?: string | null;
};

/** The words of a provision and everything beneath it, set out as the Act prints them. */
export function ProvisionBody({ node, ...shared }: Shared & { node: ProvisionNode }) {
  return (
    <>
      <ProvisionText node={node} {...shared} />
      {node.children.map((child) => (
        <Provision key={child.id} node={child} {...shared} warned={node.missing_change} />
      ))}
    </>
  );
}

function Provision({ node, ...shared }: Shared & { node: ProvisionNode }) {
  const number = printedNumber(node);
  const isTarget = node.id === shared.target;
  const Heading = isContainer(node.kind) ? "h2" : "h3";
  return (
    <div id={node.id} className={`mt-3 ${isTarget ? "-mx-2 bg-tint px-2 py-1" : ""}`}>
      {node.heading && (
        <Heading
          className={`font-sans font-semibold ${isContainer(node.kind) ? "mt-8 text-xl" : "mt-6"}`}
        >
          {number} {node.heading}
        </Heading>
      )}
      <div className={node.heading || !number ? "" : "flex flex-wrap gap-x-2.5 sm:flex-nowrap"}>
        {!node.heading && number && <span className="shrink-0">{number}</span>}
        <div className="min-w-0 flex-1 basis-40">
          <ProvisionBody node={node} {...shared} />
        </div>
      </div>
    </div>
  );
}

function ProvisionText({
  node,
  quotes = [],
  activeClaim,
  warned,
}: Shared & { node: ProvisionNode }) {
  const own = quotes.filter((quote) => quote.provisionId === node.id);
  // The API counts characters as Python does, by code point.
  const characters = Array.from(node.text);
  return (
    <>
      <MissingChange>{node.missing_change === warned ? null : node.missing_change}</MissingChange>
      {node.status !== "in_force" && (
        <p className="font-sans font-semibold text-alert">{PROVISION_STATUS[node.status]}</p>
      )}
      {node.kind === "table" ? (
        <Table
          label={node.label}
          rows={readTable(characters)}
          quotes={own}
          activeClaim={activeClaim}
        />
      ) : node.text.includes(" | ") ? (
        readScheduleText(characters).map((block, index) =>
          "table" in block ? (
            <Table
              key={index}
              label={node.label}
              rows={block.table}
              quotes={own}
              activeClaim={activeClaim}
            />
          ) : (
            <div key={index} className="mt-3">
              {block.column && (
                <p className="font-sans text-[0.9375rem] text-muted">{block.column}</p>
              )}
              <p>
                <QuotedText {...block.words} quotes={own} activeClaim={activeClaim} />
              </p>
            </div>
          ),
        )
      ) : (
        node.text && (
          <p className="whitespace-pre-line">
            <QuotedText characters={characters} quotes={own} activeClaim={activeClaim} />
          </p>
        )
      )}
      {node.amendment_notes.map((note) => (
        <p key={note} className="mt-1 font-sans text-[0.9375rem] text-muted">
          Amendment: {note}
        </p>
      ))}
    </>
  );
}

type Quoted = { quotes: Quote[]; activeClaim?: number };

/** A table of the Act. It scrolls sideways where the screen is narrower than its columns. */
function Table({ label, rows, ...marks }: Quoted & { label: string; rows: Cell[][] }) {
  const width = Math.max(...rows.map((row) => row.length));
  const header = headerRows(rows);
  const cells = (row: Cell[], Tag: "th" | "td") =>
    row.map((cell, column) => (
      <Tag
        key={column}
        // The Acts print a short row's last cell across the columns that are left.
        colSpan={column === row.length - 1 ? width - column : 1}
        className={`border border-rule px-3 py-2 text-left align-top ${Tag === "th" ? "bg-tint font-semibold" : ""} ${column === 0 ? "" : "min-w-36 sm:min-w-28"}`}
      >
        <QuotedText {...cell} {...marks} />
      </Tag>
    ));
  return (
    <div
      // It scrolls, so a keyboard has to be able to reach it.
      tabIndex={0}
      role="region"
      aria-label={label}
      className="my-4 overflow-x-auto"
    >
      <table className="w-full border-collapse font-sans text-base leading-snug">
        <thead>
          {rows.slice(0, header).map((row, index) => (
            <tr key={index}>{cells(row, "th")}</tr>
          ))}
        </thead>
        <tbody>
          {rows.slice(header).map((row, index) => (
            <tr key={index}>{cells(row, "td")}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** ``start`` is where these characters begin in the provision, which is what quotes count from. */
function QuotedText({
  characters,
  start: from = 0,
  quotes,
  activeClaim,
}: Quoted & { characters: string[]; start?: number }) {
  const last = characters.length;
  const inside = quotes
    .map((quote) => ({
      claim: quote.claim,
      start: Math.max(0, quote.start - from),
      end: Math.min(last, quote.end - from),
    }))
    .filter(({ start, end }) => start < end);
  if (inside.length === 0) return characters.join("");
  const cuts = new Set([0, last, ...inside.flatMap(({ start, end }) => [start, end])]);
  const edges = [...cuts].sort((a, b) => a - b);
  return edges.slice(0, -1).map((start, index) => {
    const end = edges[index + 1];
    const words = characters.slice(start, end).join("");
    const claims = inside.filter((q) => q.start <= start && q.end >= end).map((q) => q.claim);
    if (claims.length === 0) return <span key={start}>{words}</span>;
    return (
      <mark
        key={start}
        className="quote"
        data-active={activeClaim !== undefined && claims.includes(activeClaim)}
      >
        {words}
      </mark>
    );
  });
}
