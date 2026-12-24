"""Reads a PDF of an Act into lines, with footnotes kept apart from the text.

In the text, a footnote mark such as a raised "1" becomes MARK_OPEN + "1" + MARK_CLOSE, so that a
later step can tell which provision the footnote belongs to.
"""

import ctypes
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

MARK_OPEN = "\ue000"
MARK_CLOSE = "\ue001"

_NOTE_WORDS = re.compile(
    r"\b(Ins|Subs|Added|Omitted|Rep)\.? by|\bw\.\s?e\.\s?f|\bvide\b|\bibid|Gazette of India"
    r"|Short title given|has been (extended|applied|declared)|^\S+ \d+\w* \w+,? \d{4}\b"
)
_FOOTNOTE = re.compile(r"^\*?(\d{1,2}|\*+)\s*\.?\s+(?=\S)")
_SYMBOLS = re.compile("[\U0001d400-\U0001d7ff\u210e\u037e]")
_RAISED = re.compile(f"{MARK_OPEN}(.*?){MARK_CLOSE}")
_PAGE_NUMBER = re.compile(r"^\d{1,4}$")


@dataclass(frozen=True)
class Line:
    page: int
    text: str
    bold: bool = False
    centered: bool = False
    row: bool = False  # a whole row of a table


@dataclass(frozen=True)
class Document:
    lines: tuple[Line, ...]
    footnotes: dict[tuple[int, str], str]
    titled: bool = False  # whether each section's heading was printed on a line above it


@dataclass(frozen=True, slots=True)
class Char:
    text: str
    size: float
    bold: bool
    left: float
    right: float
    baseline: float
    spaced: bool = False  # whether PDFium sees a space before it


CharRow = list[Char]


def read_pdf(path: Path) -> Document:
    lines: list[Line] = []
    footnotes: dict[tuple[int, str], str] = {}
    with pdfium.PdfDocument(path) as pdf:
        pages = [(page.get_width(), rows_of(list(chars_of(page)))) for page in pdf]
    body_size = body_size_of([rows for _, rows in pages])
    for number, (width, rows) in enumerate(pages, start=1):
        body, notes = _read_page(rows, number, width, body_size)
        lines += [line for _, line in body]
        footnotes.update(notes)
    return Document(tuple(lines), footnotes)


def _read_page(
    rows: list[CharRow], number: int, width: float, body_size: float
) -> tuple[list[tuple[float, Line]], dict[tuple[int, str], str]]:
    """The lines on a page, each with its height on the page, and the footnotes."""
    body, notes = _split_footnotes(rows, body_size)
    kept = list(lines_of(body, number, width, body_size))
    return kept, {(number, mark): text for mark, text in _footnotes(notes).items()}


def lines_of(
    rows: list[CharRow], number: int, width: float, body_size: float
) -> Iterator[tuple[float, Line]]:
    for row in rows:
        line = _line(row, number, width, body_size)
        if line.text and not (line.centered and _PAGE_NUMBER.match(line.text)):
            yield row[0].baseline, line


def table_cells(
    page: pdfium.PdfPage, columns: list[int], spans: list[tuple[int, int]]
) -> Iterator[list[str]]:
    """The text in each cell of a ruled table, given where its lines are."""
    chars = list(chars_of(page))
    for top, bottom in spans:
        row = [c for c in chars if bottom - 1 < c.baseline < top]
        yield [
            " ".join(
                text_of(line, None).strip()
                for line in rows_of([c for c in row if left - 1 <= c.left < right - 1])
            )
            for left, right in pairwise(columns)
        ]


def chars_of(page: pdfium.PdfPage) -> Iterator[Char]:
    text = page.get_textpage()
    matrix, box = raw.FS_MATRIX(), raw.FS_RECTF()
    x, y, flags = ctypes.c_double(), ctypes.c_double(), ctypes.c_int()
    font = ctypes.create_string_buffer(128)
    spaced = False
    for index in range(text.count_chars()):
        # Spaces and line breaks that PDFium guesses are left out, because text_of adds its own.
        if raw.FPDFText_IsGenerated(text, index) == 1:
            spaced = True
            continue
        code = raw.FPDFText_GetUnicode(text, index)
        character = "-" if code == 2 else chr(code)  # PDFium returns 2 for a hyphen at a line end
        if code == 0 or character in "\r\n":
            continue
        raw.FPDFText_GetMatrix(text, index, matrix)
        # Skips the slanted "India Code" watermark, whose letters land inside the lines.
        if abs(matrix.b) > 0.01 or abs(matrix.c) > 0.5 * abs(matrix.d):
            continue
        raw.FPDFText_GetLooseCharBox(text, index, box)
        raw.FPDFText_GetCharOrigin(text, index, x, y)
        raw.FPDFText_GetFontInfo(text, index, font, 128, flags)
        yield Char(
            text=character,
            size=raw.FPDFText_GetFontSize(text, index) * math.hypot(matrix.c, matrix.d),
            bold=b"bold" in font.value.lower(),
            left=box.left,
            right=box.right,
            baseline=y.value,
            spaced=spaced,
        )
        spaced = False


def body_size_of(pages: list[list[CharRow]]) -> float:
    sizes = Counter(
        round(c.size, 1) for rows in pages for row in rows for c in row if c.text.strip()
    )
    if not sizes:
        raise ValueError("The PDF has no text layer, so it is probably a scan.")
    return sizes.most_common(1)[0][0]


def rows_of(chars: list[Char]) -> list[CharRow]:
    """Groups characters into printed lines, top to bottom. A raised mark joins its line."""
    if not chars:
        return []
    normal = _largest_common_size(chars)
    rows: list[CharRow] = []
    baselines: list[float] = []
    # Small characters last, so that each raised mark finds its line already there.
    for char in sorted(chars, key=lambda c: (c.size < normal * 0.75, -c.baseline, c.left)):
        small = char.size < normal * 0.75
        above = normal * 0.9 if small else normal * 0.2
        # Sorted from the top down, so a full-size letter can only belong to a recent line.
        recent = 0 if small else max(0, len(baselines) - 3)
        candidates = enumerate(baselines[recent:], start=recent)
        near = [
            (abs(char.baseline - line), index)
            for index, line in candidates
            if -normal * 0.2 <= char.baseline - line <= above
        ]
        if near:
            rows[min(near)[1]].append(char)
        else:
            rows.append([char])
            baselines.append(char.baseline)
    order = sorted(range(len(rows)), key=lambda i: -baselines[i])
    inked = (rows[i] for i in order if any(c.text.strip() for c in rows[i]))
    return [sorted(row, key=lambda c: c.left) for row in inked]


def _split_footnotes(rows: list[CharRow], body_size: float) -> tuple[list[CharRow], list[CharRow]]:
    """Footnotes start at the first small line that is a note, if most lines below are small too.

    Some pages set the Act itself in small type, so a note's mark must also appear, raised, in
    the text above it, or the note must read like one ("Ins. by Act ...").
    """
    end = len(rows)
    if end and _PAGE_NUMBER.match(text_of(rows[-1], None).strip()):
        end -= 1
    # A page set a point smaller than the rest has smaller footnotes too.
    page_size = _largest_common_size([c for row in rows[:end] for c in row])
    text_size = min(body_size, page_size) if page_size > body_size * 0.85 else body_size
    small = [_main_size(row) < text_size * 0.93 for row in rows[:end]]
    marks = {m for row in rows[:end] for m in _RAISED.findall(text_of(row, body_size))}
    for start in range(end):
        if not small[start] or sum(small[start:]) < 0.6 * (end - start):
            continue
        text = text_of(rows[start], None)
        match = _FOOTNOTE.match(text)
        if match and (match[1] in marks or match[1].startswith("*") or _reads_like_a_note(text)):
            return rows[:start], rows[start:end]
    return rows[:end], []


def _reads_like_a_note(text: str) -> bool:
    # "48. [Execution barred.] Rep. by ..." is a repealed section, not a note.
    return bool(_NOTE_WORDS.search(text)) and not re.match(r"\S+\s*\[", text)


def _largest_common_size(chars: list[Char]) -> float:
    """The size of the text, not the footnotes, even on a page where the footnotes are longer."""
    sizes = Counter(round(c.size, 1) for c in chars if c.text.strip())
    return max((s for s, n in sizes.items() if n > 0.1 * sizes.total()), default=1.0)


def _main_size(row: CharRow) -> float:
    return Counter(c.size for c in row if c.text.strip()).most_common(1)[0][0]


def _footnotes(rows: list[CharRow]) -> dict[str, str]:
    notes: dict[str, str] = {}
    mark = ""
    for row in rows:
        text = text_of(row, None).strip()
        if match := _FOOTNOTE.match(text):
            mark, text = match[1], text[match.end() :]
            notes[mark] = text
        elif mark:
            notes[mark] = f"{notes[mark]} {text}"
    return notes


def _line(row: CharRow, page: int, width: float, body_size: float) -> Line:
    ink = [c for c in row if c.text.strip()]
    left, right = ink[0].left, width - ink[-1].right
    first = [c for c in ink if c.size > body_size * 0.75 and c.text != "["][:4]
    return Line(
        page=page,
        text=text_of(row, body_size).strip(),
        bold=bool(first) and all(c.bold for c in first),
        centered=abs(left - right) < width * 0.04 and left > width * 0.17,
    )


def text_of(row: CharRow, body_size: float | None) -> str:
    """Joins characters, adding the spaces that a PDF leaves out. Marks footnotes if asked."""
    if body_size is not None:  # a page may be set smaller than the rest
        body_size = _main_size(row)
    out: list[str] = []
    previous: Char | None = None
    in_mark = False
    for char in row:
        raised = (
            body_size is not None
            and char.size < body_size * 0.75
            and (char.text.isdigit() or char.text == "*" or (in_mark and char.text in "abcdef"))
        )
        if in_mark and not raised:
            out.append(MARK_CLOSE)
        # An "f" leans over the space after it, which can hide the gap in "of any".
        if previous is not None and (
            char.left - previous.right > char.size * 0.18 or (char.spaced and previous.text == "f")
        ):
            out.append(" ")
        if raised and not in_mark:
            out.append(MARK_OPEN)
        in_mark = raised
        out.append(char.text)
        previous = char
    if in_mark:
        out.append(MARK_CLOSE)
    # PDFium gives rare characters as two halves, which only mean something together.
    whole = "".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    # A few PDFs set italics and asterisks in symbol fonts.
    plain = _SYMBOLS.sub(lambda m: unicodedata.normalize("NFKC", m[0]), whole)
    return re.sub(r"\s+", " ", plain.replace("\uf02a", "*"))
