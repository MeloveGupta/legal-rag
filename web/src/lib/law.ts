import type { components } from "@/api/schema";

import { readable } from "./tables";

type Schemas = components["schemas"];
export type ActSummary = Schemas["ActSummary"];
export type Answer = Schemas["Answer"];
export type Citation = Schemas["Citation"];
export type MappingResult = Schemas["MappingResult"];
export type OutlineItem = Schemas["OutlineItem"];
export type ProvisionNode = Schemas["ProvisionNode"];
export type ProvisionPage = Schemas["ProvisionPage"];
export type ProvisionRef = Schemas["ProvisionRef"];
export type SearchHit = Schemas["SearchHit"];
type Kind = Schemas["ProvisionKind"];

const CONTAINERS = new Set<Kind>(["part", "chapter", "heading", "schedule", "order"]);
const UNITS = new Set<Kind>(["preamble", "section", "article", "rule", "entry"]);
const BRACKETED = new Set<Kind>(["subsection", "clause", "subclause", "paragraph"]);

export const isContainer = (kind: Kind) => CONTAINERS.has(kind);
export const isUnit = (kind: Kind) => UNITS.has(kind);

/** Act and provision ids are already safe, readable paths. */
export const lawHref = (id: string) => `/acts/${id}`;

export const askHref = (question: string) => `/ask?q=${encodeURIComponent(question)}`;

/**
 * The question to ask, with the law the visitor chose. Search keeps to the Acts a question names,
 * and leaves out repealed ones unless it names them.
 */
export function fullQuestion(question: string, { law, old }: { law: string; old: boolean }) {
  const acts =
    law ||
    (old ? "the Indian Penal Code, the Code of Criminal Procedure or the Indian Evidence Act" : "");
  return acts ? `${question} (under ${acts})` : question;
}

export const searchHref = (query: string) => `/search?q=${encodeURIComponent(query)}`;

export const pdfHref = (sourceUrl: string, page: number) => `${sourceUrl}#page=${page}`;

/** The number as it is printed beside a provision: "5.", "(1)", "Chapter II". */
export function printedNumber({ kind, number }: { kind: Kind; number: string | null }) {
  if (BRACKETED.has(kind)) return number ? `(${number})` : "";
  if (kind === "section" || kind === "rule" || kind === "entry") return number ? `${number}.` : "";
  // The words "Provided that" already say what a proviso is.
  if (kind === "proviso" || kind === "heading" || kind === "table") return "";
  const name = kind[0].toUpperCase() + kind.slice(1);
  return number ? `${name} ${number}` : name;
}

export const ACT_STATUS: Record<ActSummary["status"], string> = {
  in_force: "In force",
  partly_in_force: "Partly in force",
  not_yet_in_force: "Not yet in force",
  repealed: "Repealed",
};

/** Periods of law, each with its colour. */
export const PERIODS = [
  { name: "Before 1900", from: 0, field: "field-vermilion" },
  { name: "1900 to 1946", from: 1900, field: "field-pink" },
  { name: "1947 to 1969", from: 1947, field: "field-yellow" },
  { name: "1970 to 1989", from: 1970, field: "field-sky" },
  { name: "1990 to 2009", from: 1990, field: "field-blue" },
  { name: "2010 on", from: 2010, field: "field-green" },
];

export const periodOf = (year: number) => PERIODS.findLast((period) => year >= period.from)!;

/** Every word of a provision, in order and on one line. */
export function wordsOf(node: ProvisionNode): string {
  return [readable(node.text), ...node.children.map(wordsOf)].join(" ").replace(/\s+/g, " ").trim();
}

export const PROVISION_STATUS: Record<ProvisionNode["status"], string> = {
  in_force: "In force",
  not_yet_in_force: "Not yet in force",
  omitted: "Omitted",
  repealed: "Repealed",
};

export function units(items: OutlineItem[]): OutlineItem[] {
  return items.flatMap((item) => (isUnit(item.kind) ? [item] : units(item.children)));
}

const plain = (text: string) =>
  text
    .toLowerCase()
    .replace(/([a-z]{2})(\d)/g, "$1 $2")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();

/** Reads "IPC 420", "section 420 of the IPC" or "420 ipc" as an Act and a section number. */
export function readSectionQuery(query: string, acts: ActSummary[]) {
  const words = ` ${plain(query)} `;
  const names = acts
    .flatMap((act) =>
      [
        act.cite_as,
        ...act.aliases,
        act.title,
        act.title.replace(/^the /i, "").replace(/,? \d{4}$/, ""),
      ].map((name) => ({ act, name: ` ${plain(name)} ` })),
    )
    // The longest name wins, so that an Act whose name contains another's is still found.
    .sort((a, b) => b.name.length - a.name.length);
  const match = names.find(({ name }) => words.includes(name));
  const rest = (match ? words.replace(match.name, " ") : words).replace(
    /\b(of|in|the|act|section|sec|s|article|art|rule|r)\b/g,
    " ",
  );
  const numbers = (rest.match(/\b\d+ ?[a-z]{0,2}\b/g) ?? []).map((found) => found.replace(" ", ""));
  // "IPC 1860 s. 420" gives the Act's year as well as the section.
  const number = numbers.find((found) => found !== String(match?.act.year)) ?? numbers[0];
  return { act: match?.act, number: number?.toUpperCase() };
}

/** The sections an answer quotes or, when it quotes none, the ones it suggests, without repeats. */
export async function citedPages(
  answer: Answer,
  getPage: (provisionId: string) => Promise<ProvisionPage | null>,
): Promise<ProvisionPage[]> {
  const cited = answer.claims.flatMap((claim) => claim.citations.map((c) => c.provision.id));
  const ids = new Set(cited.length > 0 ? cited : answer.related.map((provision) => provision.id));
  const pages = await Promise.all([...ids].map(getPage));
  const bySection = new Map(pages.flatMap((page) => (page ? [[page.provision.id, page]] : [])));
  return [...bySection.values()];
}

/** Something to type in the old-to-new box that has a result. */
export const exampleSection = (old?: ActSummary) =>
  old?.is_sample ? `${old.cite_as} s. 9` : "IPC 420";
