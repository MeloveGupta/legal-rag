/** A cell, and where its words begin in the table's text, counted in characters. */
export type Cell = { characters: string[]; start: number };

/**
 * Reads the text of a table: "|" stands between cells and "||" between rows. Cells keep their place
 * in the text, so that a quote can still be marked in them.
 */
export function readTable(characters: string[]): Cell[][] {
  const rows: Cell[][] = [[]];
  let start = 0;
  function endCell(end: number) {
    let [from, to] = [start, end];
    while (from < to && characters[from] === " ") from++;
    while (to > from && characters[to - 1] === " ") to--;
    rows.at(-1)!.push({ characters: characters.slice(from, to), start: from });
  }
  for (let at = 0; at < characters.length; at++) {
    if (characters[at] !== "|") continue;
    endCell(at);
    if (characters[at + 1] === "|") {
      rows.push([]);
      at++;
    }
    start = at + 1;
  }
  endCell(characters.length);
  return rows;
}

/** The rows at the top that name the columns: their titles, and often their letters. */
export function headerRows(rows: Cell[][]) {
  const lettered = rows[1]?.every(({ characters }) => /^\(?[A-Z]?\)?$/.test(characters.join("")));
  return lettered ? 2 : 1;
}

/** Words quoted from a table, with a dot where one cell ends and the next begins. */
export const readable = (words: string) => words.replace(/\s*\|[\s|]*/g, " · ");

export type Block = { column?: string; words: Cell } | { table: Cell[][] };

const TITLE = "Sl. No.";

/**
 * Reads a schedule that is laid out as a table. Its rows are provisions of their own, numbered in
 * column A, so a row's words begin at column B. The opening words of a schedule, or a cell of a row,
 * can run on into the titles of a table.
 */
export function readScheduleText(characters: string[]): Block[] {
  const rows = readTable(characters);
  const [first, ...rest] = rows;
  if (rows.length === 1) return columns(first);
  if (headerRows(rows) < 2) return [{ table: rows }];

  const joined = first[first.length - rest[0].length];
  const at = joined?.characters.join("").lastIndexOf(TITLE) ?? -1;
  if (at < 0) return [{ table: rows }];
  const split = Array.from(joined.characters.join("").slice(0, at)).length;
  const before = [
    ...first.slice(0, first.length - rest[0].length),
    { characters: joined.characters.slice(0, split), start: joined.start },
  ];
  const title = { characters: joined.characters.slice(split), start: joined.start + split };
  const titles = [title, ...first.slice(first.length - rest[0].length + 1)];
  return [...columns(before), { table: [titles, ...rest] }];
}

const columns = (cells: Cell[]): Block[] =>
  cells.map((words, index) => ({
    column: cells.length > 1 ? `Column ${String.fromCharCode(66 + index)}` : undefined,
    words,
  }));
