import {
  isContainer,
  printedNumber,
  PROVISION_STATUS,
  type Citation,
  type ProvisionNode,
} from "@/lib/law";

/** A quoted stretch of a provision's text, and the claim that relies on it. */
export type Quote = Pick<Citation, "start" | "end"> & { provisionId: string; claim: number };

type Shared = {
  quotes?: Quote[];
  activeClaim?: number;
  /** The provision a link pointed at, picked out from the section around it. */
  target?: string;
};

/** The words of a provision and everything beneath it, set out as the Act prints them. */
export function ProvisionBody({ node, ...shared }: Shared & { node: ProvisionNode }) {
  return (
    <>
      <ProvisionText node={node} {...shared} />
      {node.children.map((child) => (
        <Provision key={child.id} node={child} {...shared} />
      ))}
    </>
  );
}

function Provision({ node, ...shared }: Shared & { node: ProvisionNode }) {
  const number = printedNumber(node);
  const isTarget = node.id === shared.target;
  const Heading = isContainer(node.kind) ? "h2" : "h3";
  return (
    <div
      id={node.id}
      className={`mt-3 ${isTarget ? "-mx-2 bg-mark px-2 py-1 text-[#10211a]" : ""}`}
    >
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

function ProvisionText({ node, quotes = [], activeClaim }: Shared & { node: ProvisionNode }) {
  const own = quotes.filter((quote) => quote.provisionId === node.id);
  return (
    <>
      {node.status !== "in_force" && (
        <p className="font-sans font-semibold text-thread">{PROVISION_STATUS[node.status]}</p>
      )}
      {node.text && (
        <p className="whitespace-pre-line">
          <QuotedText text={node.text} quotes={own} activeClaim={activeClaim} />
        </p>
      )}
      {node.amendment_notes.map((note) => (
        <p key={note} className="mt-1 font-sans text-[0.9375rem] text-muted">
          Amendment: {note}
        </p>
      ))}
    </>
  );
}

function QuotedText({
  text,
  quotes,
  activeClaim,
}: {
  text: string;
  quotes: Quote[];
  activeClaim?: number;
}) {
  if (quotes.length === 0) return text;
  // The API counts characters as Python does, by code point.
  const characters = Array.from(text);
  const cuts = new Set([0, characters.length, ...quotes.flatMap(({ start, end }) => [start, end])]);
  const edges = [...cuts].sort((a, b) => a - b);
  return edges.slice(0, -1).map((start, index) => {
    const end = edges[index + 1];
    const words = characters.slice(start, end).join("");
    const claims = quotes.filter((q) => q.start <= start && q.end >= end).map((q) => q.claim);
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
