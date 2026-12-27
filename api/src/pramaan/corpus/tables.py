"""Reads ruled tables, so that each cell keeps its own words instead of mixing with its neighbours.

A row is written as "2. | Any sum received | Nil.", and rows are joined with "||". A cell can hold
a table of its own, and a table can run on over many pages.
"""

import ctypes
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Char, rows_of, text_of

CELL = " | "
ROW = " || "
BROKEN = "\ue002"  # where a line ended in a hyphen, which may or may not belong to the word
_NEAR = 2.0  # points between two lines that are meant to be one
_TOUCH = 1.0  # points between two lines that meet. A table can end 1.5 points inside its cell.


@dataclass(frozen=True)
class _Rule:
    """One straight line. ``at`` is where it sits, and it runs from ``start`` to ``end``."""

    at: float
    start: float
    end: float

    def covers(self, at: float, point: float, near: float = _NEAR) -> bool:
        return abs(self.at - at) <= near and self.start - near <= point <= self.end + near


@dataclass
class Cell:
    column: int
    parts: list["str | Table"] = field(default_factory=list)

    def text(self) -> str:
        parts = [p if isinstance(p, str) else p.text() for p in self.parts]
        return join_lines(parts)


@dataclass
class Row:
    cells: list[Cell]

    def text(self) -> str:
        return CELL.join(cell.text() for cell in self.cells)


@dataclass
class Table:
    page: int
    top: float
    columns: list[float]
    rows: list[Row]

    def text(self) -> str:
        return ROW.join(row.text() for row in self.rows)

    def absorb(self, later: "Table") -> bool:
        """Takes in the part of this table that is printed on the next page."""
        same = len(self.columns) == len(later.columns) and all(
            abs((a - self.columns[0]) - (b - later.columns[0])) < 4 * _NEAR
            for a, b in zip(self.columns, later.columns, strict=True)
        )
        rows = list(later.rows)
        heads = [_letters(row) for row in self.rows[:3]]
        if not same and not (rows and heads and _letters(rows[0]) == heads[0]):
            return False
        while rows and heads and _letters(rows[0]) == heads[0]:  # the header is printed again
            rows.pop(0)
            heads.pop(0)
        rows = [row for row in rows if row.text().strip(" |")]  # an empty row can follow the header
        if rows and self.rows and _is_unfinished(self.rows[-1], rows[0]):
            _carry_on(self.rows[-1], rows.pop(0))
        self.rows += rows
        return True


def _letters(row: Row) -> str:
    return re.sub(r"[^a-z0-9|]", "", row.text().lower())


def _is_unfinished(row: Row, rest: Row) -> bool:
    """Whether a page break fell inside a row, or a row without its own number starts the page."""
    if rest.cells[0].text():
        return False
    before = {cell.column: cell.text() for cell in row.cells}
    parts = [cell for cell in rest.cells if cell.text()]
    ended = all(re.search(r"[.;:]\W*$", before.get(cell.column) or ".") for cell in parts)
    opens = all(re.match(r"\W*[A-Z(]", cell.text()) for cell in parts)
    return len(parts) < len(rest.cells) - 1 or not (ended and opens)


def _is_cut(row: Row, rest: Row) -> bool:
    """Whether a line is drawn through the middle of a row, which happens once or twice."""
    before = {cell.column: cell.text() for cell in row.cells}
    return not rest.cells[0].text() and any(
        re.search(r"[a-z,-]$", before.get(cell.column, "")) and re.match(r"[a-z]", cell.text())
        for cell in rest.cells
    )


def _carry_on(row: Row, rest: Row) -> None:
    for cell in rest.cells:
        parts = list(cell.parts)
        home = next((c for c in reversed(row.cells) if c.column == cell.column), None)
        if home is None:
            row.cells.append(cell)
            continue
        last = home.parts[-1] if home.parts else None
        inner = parts[0] if parts else None
        if isinstance(last, Table) and isinstance(inner, Table) and last.absorb(inner):
            parts.pop(0)
        home.parts += parts


def join_lines(parts: Iterable[str]) -> str:
    """Joins printed lines, and leaves a mark where a hyphen ended one."""
    out = ""
    for part in filter(None, (p.strip() for p in parts)):
        glue = "" if not out else BROKEN if re.search(r"[A-Za-z]-$", out) else " "
        out += glue + part
    return re.sub(r"\s*_{4,}\s*", " ", out)  # a line drawn between two parts of a cell


def take_tables(
    page: pdfium.PdfPage, number: int, chars: list[Char]
) -> tuple[list[Table], list[Char], float]:
    """The tables on a page, the characters outside them, and where a line starts the footnotes."""
    across, down = _rules(page)
    grids = sorted((g for g in _grids(across, down) if g.is_table), key=lambda g: g.area)
    loose = [r for r in across if not any(r in g.across for g in grids)]
    for rule in loose:
        if rule.end - rule.start < 45:
            chars = _with_fraction(chars, rule, page.get_width() / 2)
    inside: dict[int, list[_Grid]] = {id(g): [] for g in grids}
    outermost: list[_Grid] = []
    for index, grid in enumerate(grids):
        holder = next((g for g in grids[index + 1 :] if g.holds(grid)), None)
        (inside[id(holder)] if holder else outermost).append(grid)

    def read(grid: _Grid, own: list[Char]) -> Table:
        nested = []
        for inner in inside[id(grid)]:
            nested.append(read(inner, [c for c in own if inner.has(c)]))
            own = [c for c in own if not inner.has(c)]
        rows: list[Row] = []
        for row in _read_rows(grid, own, nested, number):
            if rows and _is_cut(rows[-1], row):
                _carry_on(rows[-1], row)
            else:
                rows.append(row)
        return Table(number, grid.ys[0], grid.xs, rows)

    tables = [read(g, [c for c in chars if g.has(c)]) for g in outermost]
    left = [c for c in chars if not any(g.has(c) for g in outermost)]
    floor = [r.at for r in loose if r.start < 26 and 105 < r.end - r.start < 113]
    return sorted(tables, key=lambda t: -t.top), left, min(floor, default=0)


@dataclass
class _Grid:
    across: list[_Rule]
    down: list[_Rule]
    xs: list[float]  # left to right
    ys: list[float]  # top to bottom

    @property
    def is_table(self) -> bool:
        return len(self.xs) > 2 and len(self.ys) > 1

    @property
    def area(self) -> float:
        return (self.xs[-1] - self.xs[0]) * (self.ys[0] - self.ys[-1])

    def holds(self, other: "_Grid") -> bool:
        x, y = (other.xs[0] + other.xs[-1]) / 2, (other.ys[0] + other.ys[-1]) / 2
        return self.xs[0] < x < self.xs[-1] and self.ys[-1] < y < self.ys[0]

    def has(self, char: Char) -> bool:
        middle = (char.left + char.right) / 2
        return self.xs[0] < middle < self.xs[-1] and self.ys[-1] < char.baseline < self.ys[0]


def _with_fraction(chars: list[Char], bar: _Rule, middle: float) -> list[Char]:
    """Writes a fraction on one line, as "(A \u00d7 B) / C". A bar under "<" makes it "\u2264"."""
    over = [c for c in chars if bar.covers(bar.at, (c.left + c.right) / 2)]
    above = [c for c in over if 0 < c.baseline - bar.at < 12]
    below = [c for c in over if 5 < bar.at - c.baseline < 14]
    words = [
        "".join(text_of(row, None) for row in rows_of(part)).strip() for part in (above, below)
    ]
    if words[0].startswith("<"):  # the bar can be long enough to reach the next character
        return [replace(c, text="\u2264") if c in above and c.text == "<" else c for c in chars]
    # The same short line, centred, is printed under each chapter's number.
    if not all(words) or abs((bar.start + bar.end) / 2 - middle) < 1:
        return chars
    top, bottom = (f"({w})" if " " in w else w for w in words)
    rest = [c for c in chars if c not in above and c not in below]
    level = min((c.baseline for c in rest if abs(c.baseline - bar.at) < 6), default=bar.at - 3)
    size = above[0].size
    return [*rest, Char(f"{top} / {bottom}", size, False, bar.start, bar.end, level)]


def _rules(page: pdfium.PdfPage) -> tuple[list[_Rule], list[_Rule]]:
    across, down = [], []
    fill, stroke = ctypes.c_int(), ctypes.c_int()
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH]):
        raw.FPDFPath_GetDrawMode(item, fill, stroke)
        left, bottom, right, top = item.get_bounds()
        if stroke.value and top - bottom < 2 <= right - left:
            across.append(_Rule((top + bottom) / 2, left, right))
        elif stroke.value and right - left < 2 <= top - bottom:
            down.append(_Rule((left + right) / 2, bottom, top))
    return across, down


def _grids(across: list[_Rule], down: list[_Rule]) -> Iterator[_Grid]:
    # Lines that touch belong to one table. A table inside a cell touches only itself.
    groups: list[tuple[list[_Rule], list[_Rule]]] = []
    for is_across, rule in [*((True, r) for r in across), *((False, r) for r in down)]:
        joined: tuple[list[_Rule], list[_Rule]] = ([rule], []) if is_across else ([], [rule])
        apart = []
        for group in groups:
            crossing = group[1] if is_across else group[0]
            along = group[0] if is_across else group[1]
            touches = any(
                rule.covers(rule.at, c.at, _TOUCH) and c.covers(c.at, rule.at, _TOUCH)
                for c in crossing
            ) or any(
                rule.covers(a.at, a.start, _TOUCH) or rule.covers(a.at, a.end, _TOUCH)
                for a in along
            )
            if touches:
                joined = (joined[0] + group[0], joined[1] + group[1])
            else:
                apart.append(group)
        groups = [*apart, joined]
    for rows, columns in groups:
        if rows and columns:
            xs = _places([c.at for c in columns])
            yield _Grid(rows, columns, xs, _places([r.at for r in rows])[::-1])


def _places(values: list[float]) -> list[float]:
    places: list[float] = []
    for value in sorted(values):
        if not places or value - places[-1] > _NEAR:
            places.append(value)
    return places


def _read_rows(grid: _Grid, chars: list[Char], nested: list[Table], page: int) -> Iterator[Row]:
    """Rows start where a line crosses the first column. Merged cells are read once."""
    xs, ys = grid.xs, grid.ys
    bands, columns = range(len(ys) - 1), range(len(xs) - 1)
    owner: dict[tuple[int, int], tuple[int, int]] = {}
    cells: dict[tuple[int, int], list[Char]] = {}
    for band in bands:
        middle = (ys[band] + ys[band + 1]) / 2
        for column in columns:
            centre = (xs[column] + xs[column + 1]) / 2
            spot = (band, column)
            if column and not any(r.covers(xs[column], middle) for r in grid.down):
                owner[spot] = owner[band, column - 1]
            elif band and not any(r.covers(ys[band], centre) for r in grid.across):
                owner[spot] = owner[band - 1, column]
            else:
                owner[spot] = spot
                cells[spot] = []

    def place(x: float, y: float) -> tuple[int, int]:
        band = next((b for b in bands if y > ys[b + 1]), bands[-1])
        column = next((c for c in columns if x < xs[c + 1]), columns[-1])
        return owner[band, column]

    for char in chars:
        cells[place((char.left + char.right) / 2, char.baseline)].append(char)
    held: dict[tuple[int, int], list[Table]] = {spot: [] for spot in cells}
    for table in nested:
        held[place((table.columns[0] + table.columns[-1]) / 2, table.top - _NEAR)].append(table)

    row: list[Cell] = []
    for band in bands:
        if row and (band, 0) in cells:
            yield Row(row)
            row = []
        for column in columns:
            spot = (band, column)
            if spot in cells:
                lines: list[tuple[float, str | Table]] = [
                    (line[0].baseline, _with_page(text_of(line, 1.0), page))
                    for line in rows_of(cells[spot])
                ]
                lines += [(table.top, table) for table in held[spot]]
                lines.sort(key=lambda part: -part[0])
                row.append(Cell(column, [part for _, part in lines]))
    if row:
        yield Row(row)


def _with_page(text: str, page: int) -> str:
    """Footnote marks carry their page, because a cell can hold words from two pages."""
    marked = rf"{MARK_OPEN}{page}:\1{MARK_CLOSE}"
    return re.sub(rf"{MARK_OPEN}([^:{MARK_CLOSE}]*){MARK_CLOSE}", marked, text)
