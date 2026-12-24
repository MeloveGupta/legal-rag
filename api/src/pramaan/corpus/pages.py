"""Reads a PDF of an Act into lines, with footnotes kept apart from the text.

In the text, a footnote mark such as a raised "1" becomes MARK_OPEN + "1" + MARK_CLOSE, so that a
later step can tell which provision the footnote belongs to.
"""

import ctypes
import math
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as raw

MARK_OPEN = "\ue000"
MARK_CLOSE = "\ue001"

_FOOTNOTE = re.compile(r"^(\d{1,2}|\*+)\s*\.?\s+(?=\S)")
_PAGE_NUMBER = re.compile(r"^\d{1,4}$")


@dataclass(frozen=True)
class Line:
    page: int
    text: str
    bold: bool = False
    centered: bool = False


@dataclass(frozen=True)
class Document:
    lines: tuple[Line, ...]
    footnotes: dict[tuple[int, str], str]


@dataclass(frozen=True, slots=True)
class _Char:
    text: str
    size: float
    bold: bool
    left: float
    right: float
    baseline: float


_Row = list[_Char]


def read_pdf(path: Path) -> Document:
    lines: list[Line] = []
    footnotes: dict[tuple[int, str], str] = {}
    with pdfium.PdfDocument(path) as pdf:
        pages = [(page.get_width(), _rows(list(_chars(page)))) for page in pdf]
    body_size = _body_size([rows for _, rows in pages])
    for number, (width, rows) in enumerate(pages, start=1):
        body, notes = _split_footnotes(rows, body_size)
        for row in body:
            line = _line(row, number, width, body_size)
            if line.text and not (line.centered and _PAGE_NUMBER.match(line.text)):
                lines.append(line)
        footnotes.update({(number, mark): text for mark, text in _footnotes(notes).items()})
    return Document(tuple(lines), footnotes)


def _chars(page: pdfium.PdfPage) -> Iterator[_Char]:
    text = page.get_textpage()
    matrix, box = raw.FS_MATRIX(), raw.FS_RECTF()
    x, y, flags = ctypes.c_double(), ctypes.c_double(), ctypes.c_int()
    font = ctypes.create_string_buffer(128)
    for index in range(text.count_chars()):
        # Spaces and line breaks that PDFium guesses are left out, because _text adds its own.
        if raw.FPDFText_IsGenerated(text, index) == 1:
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
        yield _Char(
            text=character,
            size=raw.FPDFText_GetFontSize(text, index) * math.hypot(matrix.c, matrix.d),
            bold=b"bold" in font.value.lower(),
            left=box.left,
            right=box.right,
            baseline=y.value,
        )


def _body_size(pages: list[list[_Row]]) -> float:
    sizes = Counter(
        round(c.size, 1) for rows in pages for row in rows for c in row if c.text.strip()
    )
    if not sizes:
        raise ValueError("The PDF has no text layer, so it is probably a scan.")
    return sizes.most_common(1)[0][0]


def _rows(chars: list[_Char]) -> list[_Row]:
    """Groups characters into printed lines, top to bottom. A raised mark joins its line."""
    if not chars:
        return []
    usual = Counter(round(c.size, 1) for c in chars if c.text.strip())
    normal = usual.most_common(1)[0][0] if usual else 1.0
    rows: list[_Row] = []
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


def _split_footnotes(rows: list[_Row], body_size: float) -> tuple[list[_Row], list[_Row]]:
    """Footnotes are the last run of small lines on a page that starts with a footnote mark."""
    end = len(rows)
    if end and _PAGE_NUMBER.match(_text(rows[-1], None).strip()):
        end -= 1
    start = end
    while start > 0 and max(c.size for c in rows[start - 1] if c.text.strip()) < body_size * 0.93:
        start -= 1
    while start < end and not _FOOTNOTE.match(_text(rows[start], None)):
        start += 1
    return rows[:start], rows[start:end]


def _footnotes(rows: list[_Row]) -> dict[str, str]:
    notes: dict[str, str] = {}
    mark = ""
    for row in rows:
        text = _text(row, None).strip()
        if match := _FOOTNOTE.match(text):
            mark, text = match[1], text[match.end() :]
            notes[mark] = text
        elif mark:
            notes[mark] = f"{notes[mark]} {text}"
    return notes


def _line(row: _Row, page: int, width: float, body_size: float) -> Line:
    ink = [c for c in row if c.text.strip()]
    left, right = ink[0].left, width - ink[-1].right
    first = [c for c in ink if c.size > body_size * 0.75 and c.text != "["][:4]
    return Line(
        page=page,
        text=_text(row, body_size).strip(),
        bold=bool(first) and all(c.bold for c in first),
        centered=abs(left - right) < width * 0.04 and left > width * 0.17,
    )


def _text(row: _Row, body_size: float | None) -> str:
    """Joins characters, adding the spaces that a PDF leaves out. Marks footnotes if asked."""
    if body_size is not None:  # a page may be set smaller than the rest
        body_size = Counter(c.size for c in row if c.text.strip()).most_common(1)[0][0]
    out: list[str] = []
    previous: _Char | None = None
    in_mark = False
    for char in row:
        raised = (
            body_size is not None
            and char.size < body_size * 0.75
            and (char.text.isdigit() or char.text == "*")
        )
        if in_mark and not raised:
            out.append(MARK_CLOSE)
        if previous is not None and char.left - previous.right > char.size * 0.18:
            out.append(" ")
        if raised and not in_mark:
            out.append(MARK_OPEN)
        in_mark = raised
        out.append(char.text)
        previous = char
    if in_mark:
        out.append(MARK_CLOSE)
    return re.sub(r"\s+", " ", "".join(out))
