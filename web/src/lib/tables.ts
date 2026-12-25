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
