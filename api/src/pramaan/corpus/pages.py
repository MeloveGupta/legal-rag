"""Reads a PDF of an Act into lines, with footnotes kept apart from the text.

In the text, a footnote mark such as a raised "1" becomes MARK_OPEN + "1" + MARK_CLOSE, so that a
later step can tell which provision the footnote belongs to.
"""

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pdfplumber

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


def read_pdf(path: Path) -> Document:
    lines: list[Line] = []
    footnotes: dict[tuple[int, str], str] = {}
    with pdfplumber.open(path) as pdf:
        rows_by_page = [_rows(page.chars) for page in pdf.pages]
        body_size = _body_size(char for rows in rows_by_page for row in rows for char in row)
        for page, rows in zip(pdf.pages, rows_by_page, strict=True):
            body, notes = _split_footnotes(rows, body_size)
            for row in body:
                line = _line(row, page.page_number, float(page.width), body_size)
                if line.text and not (line.centered and _PAGE_NUMBER.match(line.text)):
                    lines.append(line)
            footnotes.update(
                {(page.page_number, mark): text for mark, text in _footnotes(notes).items()}
            )
    return Document(tuple(lines), footnotes)


def _body_size(chars: Iterable[dict[str, Any]]) -> float:
    sizes = Counter(round(c["size"], 1) for c in chars if c["text"].strip())
    if not sizes:
        raise ValueError("The PDF has no text layer, so it is probably a scan.")
    return float(sizes.most_common(1)[0][0])


def _rows(chars: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Groups characters into printed lines. A raised mark overlaps the line it belongs to."""
    rows: list[list[dict[str, Any]]] = []
    spans: list[tuple[float, float]] = []
    # Tall characters first, so that each raised mark finds its line already there.
    for char in sorted(chars, key=lambda c: (-round(c["size"]), c["top"], c["x0"])):
        middle = (char["top"] + char["bottom"]) / 2
        for index, (top, bottom) in enumerate(spans):
            if top <= middle <= bottom:
                rows[index].append(char)
                break
        else:
            rows.append([char])
            spans.append((char["top"], char["bottom"]))
    order = sorted(range(len(rows)), key=lambda i: spans[i][0])
    return [sorted(rows[i], key=lambda c: c["x0"]) for i in order if _has_ink(rows[i])]


def _has_ink(row: list[dict[str, Any]]) -> bool:
    return any(c["text"].strip() for c in row)


def _split_footnotes(
    rows: list[list[dict[str, Any]]], body_size: float
) -> tuple[list[list[dict[str, Any]]], list[list[dict[str, Any]]]]:
    """Footnotes are the last run of small lines on a page that starts with a footnote mark."""
    end = len(rows)
    if end and _PAGE_NUMBER.match(_text(rows[-1], None).strip()):
        end -= 1
    start = end
    while start > 0 and max(c["size"] for c in rows[start - 1] if c["text"].strip()) < (
        body_size * 0.93
    ):
        start -= 1
    while start < end and not _FOOTNOTE.match(_text(rows[start], None)):
        start += 1
    return rows[:start], rows[start:end]


def _footnotes(rows: list[list[dict[str, Any]]]) -> dict[str, str]:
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


def _line(row: list[dict[str, Any]], page: int, width: float, body_size: float) -> Line:
    ink = [c for c in row if c["text"].strip()]
    left, right = ink[0]["x0"], width - ink[-1]["x1"]
    first = [c for c in ink if c["size"] > body_size * 0.75][:4]
    return Line(
        page=page,
        text=_text(row, body_size).strip(),
        bold=bool(first) and all("bold" in c["fontname"].lower() for c in first),
        centered=abs(left - right) < width * 0.04 and left > width * 0.17,
    )


def _text(row: list[dict[str, Any]], body_size: float | None) -> str:
    """Joins characters, adding the spaces that a PDF leaves out. Marks footnotes if asked."""
    out: list[str] = []
    previous: dict[str, Any] | None = None
    in_mark = False
    for char in row:
        raised = (
            body_size is not None
            and char["size"] < body_size * 0.75
            and (char["text"].isdigit() or char["text"] == "*")
        )
        if in_mark and not raised:
            out.append(MARK_CLOSE)
        if previous is not None and char["x0"] - previous["x1"] > char["size"] * 0.18:
            out.append(" ")
        if raised and not in_mark:
            out.append(MARK_OPEN)
        in_mark = raised
        out.append(char["text"])
        previous = char
    if in_mark:
        out.append(MARK_CLOSE)
    return re.sub(r"\s+", " ", "".join(out))
