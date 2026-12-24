"""Reads the Income Tax Department's PDF of the Income-tax Act, 2025, which India Code lacks.

It has no list of sections, prints each section's heading on a line above the section, breaks words
at line ends, and puts much of the law in tables. This module turns it into the layout that
``tree.py`` reads. The list of sections is made from the bold headings.
"""

import re
from collections import Counter
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pypdfium2 as pdfium

from pramaan.corpus.pages import (
    MARK_CLOSE,
    MARK_OPEN,
    CharRow,
    Document,
    Line,
    body_size_of,
    chars_of,
    lines_of,
    rows_of,
    text_of,
)
from pramaan.corpus.tables import BROKEN, Table, take_tables
from pramaan.law import Provision

_MARK = re.compile(f"{MARK_OPEN}[^{MARK_CLOSE}]*{MARK_CLOSE}")
_NUMBERED = re.compile(rf"^((?:{_MARK.pattern}|\[)*\d{{1,3}}[A-Z]{{0,2}}\.)\s*(?=\S)")
_TITLED = re.compile(rf"^(?:{_MARK.pattern}|\[)*(\d{{1,3}}[A-Z]{{0,2}}\.) (.+?)\.\u2014")
_NOTE = re.compile(r"^\*?(\d{1,2}[a-f]?)\.\s+(?=\S)")
_CONTINUED = re.compile(r"^\(Contd\. (from|on) page \d+\)$")
_LATER = re.compile(r"^Following clause \(\w+\) shall be inserted")
_OLD_SECTIONS = re.compile(r"\s*\[Ss?\. .* of the 1961 Act\]$")  # the publisher's own note
_CHAPTER = re.compile(r"^CHAPTER [IVXLC]+$")
_BROKEN = re.compile(rf"([A-Za-z]+)-{BROKEN}([A-Za-z]+)")

# Words set letter by letter to fill a line. All of them were found by a search and checked.
_SPACED_OUT = {
    "S p e c i f i e d": "Specified",
    "c o m m e n c i n g": "commencing",
    "i m m e d i a t e l y": "immediately",
    "f r o m a n y": "from any",
    "a s p e n s - ion": "as pension",
    "longt e r m i n - frastructure": "long-term infrastructure",
    "(ii) a n y": "(ii) any",
    "Sche-dule": "Schedule",
    "re-turn": "return",
    "under-takings": "undertakings",
    "1 0 % , i n case": "10%, in case",
}

_TAX_LAWS = "the Taxation and Other Laws (Amendment) Act, 2026 (21 of 2026)"
_TRIBUNALS = "The Tribunals Reforms Act, 2026"
_NOT_HERE = "The text here is from before that change."
# The PDF is from 31 March 2026. These provisions have been amended since then.
CHANGED_SINCE = {
    "sch1": f"Substituted by {_TAX_LAWS}. {_NOT_HERE}",
    "sch4": f"Sl. Nos. 13D to 13G and four Notes inserted by {_TAX_LAWS}. They are not here.",
    "sch4/13a": f"Clauses (d) and (e) of column D amended by {_TAX_LAWS}. {_NOT_HERE}",
    "sch4/13c": f"Clause (a) of column D omitted by {_TAX_LAWS}. {_NOT_HERE}",
    "sch4/note-3": f"Clause (c) substituted by {_TAX_LAWS}. {_NOT_HERE}",
    "sch5/5": f"Clause (b) of column D omitted by {_TAX_LAWS}. {_NOT_HERE}",
    "s361/2": f"{_TRIBUNALS} provides for a new sub-section (2), which is not here.",
}


def note_later_changes(provision: Provision) -> Provision:
    note = CHANGED_SINCE.get(provision.id.partition("/")[2])
    notes = (*provision.amendment_notes, note) if note else provision.amendment_notes
    children = tuple(note_later_changes(child) for child in provision.children)
    return provision.model_copy(update={"amendment_notes": notes, "children": children})


def read_titled_pdf(path: Path) -> Document:
    parts: list[Line | Table] = []
    footnotes: dict[tuple[int, str], str] = {}
    pages: list[tuple[float, list[Table], list[CharRow], list[CharRow]]] = []
    with pdfium.PdfDocument(path) as pdf:
        for number, page in enumerate(pdf, start=1):
            tables, rest, floor = take_tables(page, number, list(chars_of(page)))
            body = rows_of([c for c in rest if c.baseline > floor])
            notes = rows_of([c for c in rest if c.baseline <= floor])
            pages.append((page.get_width(), tables, body, notes))
    body_size = body_size_of([body for _, _, body, _ in pages])
    for number, (width, tables, body, notes) in enumerate(pages, start=1):
        _read_notes(notes, number, footnotes)
        found: list[tuple[float, Line | Table]] = []
        for table in tables:
            if notes and table.top < notes[0][0].baseline:  # the old version of a table
                last_note = next(reversed(footnotes))
                footnotes[last_note] += f" {_BROKEN.sub(r'\1\2', table.text())}"
            else:
                found.append((table.top, table))
        found += lines_of(body, number, width, body_size)
        for _, part in sorted(found, key=lambda item: -item[0]):
            last = parts[-1] if parts else None
            if isinstance(part, Table) and isinstance(last, Table) and last.absorb(part):
                continue
            parts.append(part)
    _set_aside(parts, footnotes)
    notes_read = {key: _repair(text) for key, text in footnotes.items()}
    return Document(rearrange(parts), notes_read, titled=True)


def rearrange(parts: list[Line | Table]) -> tuple[Line, ...]:
    """The lines in the layout that India Code uses, with each row of a table on its own line."""
    return tuple(_with_contents(_with_headings(_lines(parts))))


def _set_aside(parts: list[Line | Table], footnotes: dict[tuple[int, str], str]) -> None:
    """Makes a footnote of a clause that is printed in the text but is not yet in force."""
    lines = [(i, part) for i, part in enumerate(parts) if isinstance(part, Line)]
    starts = [i for i, line in lines if line.bold and _LATER.match(line.text)]
    for start in reversed(starts):
        end = next(i for i, line in lines if i > start and line.text.endswith("prescribed."))
        later = [part for part in parts[start : end + 1] if isinstance(part, Line)]
        before = parts[start - 1]
        assert isinstance(before, Line)
        footnotes[later[0].page, "+"] = " ".join(line.text for line in later)
        mark = f"{MARK_OPEN}{later[0].page}:+{MARK_CLOSE}"
        parts[start - 1 : end + 1] = [replace(before, text=before.text + mark)]


def _read_notes(rows: list[CharRow], page: int, footnotes: dict[tuple[int, str], str]) -> None:
    """Adds a page's footnotes. One that is "Contd. from" an earlier page is added to it."""
    key = next(reversed(footnotes), None)
    for row in rows:
        text = text_of(row, None).strip()
        if _CONTINUED.match(text):
            continue
        if match := _NOTE.match(text):
            key = (page, match[1])
            footnotes[key] = text[match.end() :]
        elif key:
            before = footnotes[key]
            # The notes are few, so a broken word is only joined, without checking its hyphen.
            broken = re.search(r"[a-z]-$", before) and text[:1].islower()
            footnotes[key] = before[:-1] + text if broken else f"{before} {text}"


def _lines(parts: list[Line | Table]) -> list[Line]:
    lines: list[Line] = []
    for part in parts:
        if isinstance(part, Line):
            if text := _OLD_SECTIONS.sub("", part.text):
                lines.append(replace(part, text=text))
        else:
            lines += [Line(part.page, row.text(), row=True) for row in part.rows]
    return [replace(line, text=_repair(line.text)) for line in _mend(lines)]


def _repair(text: str) -> str:
    for printed, meant in _SPACED_OUT.items():
        text = text.replace(printed, meant)
    text = re.sub(r"^(\d{1,2}|[A-Z])\. \u2014", "\\1.\u2014", text)
    return text.replace("`", "\u20b9")  # the font draws a backquote as the rupee sign


def _mend(lines: list[Line]) -> list[Line]:
    """Joins words that were broken at a line end, and keeps the hyphen in "sub-section".

    The Act itself shows which is right: "subsection" is never printed in the middle of a line.
    """
    words = [w.lower() for x in lines for w in re.findall(r"[A-Za-z-]+(?![A-Za-z-])", x.text)]
    whole = Counter(w for w in words if "-" not in w)
    hyphened = Counter(pair for w in words for pair in pairwise(w.split("-")))

    def mend(match: re.Match[str]) -> str:
        start, end = match[1], match[2]
        pair = (start.lower(), end.lower())
        keep = hyphened[pair] > whole["".join(pair)] or start.lower() in {"non", "self"}
        return f"{start}-{end}" if keep else start + end

    mended: list[Line] = []
    for line in lines:
        last = mended[-1] if mended else None
        rest = line
        if last and not last.row and not line.row and re.search(r"[A-Za-z]-$", last.text):
            end, _, words_left = line.text.partition(" ")
            mended[-1] = replace(last, text=f"{last.text}{BROKEN}{end}")
            rest = replace(line, text=words_left)
        if rest.text:
            mended.append(rest)
    return [replace(line, text=_BROKEN.sub(mend, line.text)) for line in mended]


def _with_headings(lines: list[Line]) -> list[Line]:
    """Moves each heading into its section: "18. Salaries.\u2014(1) ..."."""
    out: list[Line] = []
    for line in lines:
        number = None if line.row else _NUMBERED.match(line.text)
        heading: list[str] = []
        while number and out and _is_heading(out[-1]):
            heading.insert(0, out.pop().text)
        if number and heading:
            words = re.sub(r"[\s.]+(\]?)$", r"\1", " ".join(heading))
            line = replace(line, text=f"{number[1]} {words}.\u2014{line.text[number.end() :]}")
        out.append(line)
    return out


def _is_heading(line: Line) -> bool:
    is_title = _MARK.sub("", line.text).isupper()
    return line.bold and not line.row and not is_title and not _NUMBERED.match(line.text)


def _with_contents(lines: list[Line]) -> list[Line]:
    """Puts a list of the chapters and sections before the Act."""
    contents = [Line(1, "ARRANGEMENT OF SECTIONS", bold=True, centered=True)]
    for line in lines:
        if line.centered and line.bold and line.text == "SCHEDULE I":
            break
        if line.bold and _CHAPTER.match(line.text):
            contents.append(replace(line, page=1))
        elif not line.row and (match := _TITLED.match(line.text)):
            heading = _MARK.sub("", match[2]).strip("[] ")
            contents.append(Line(1, f"{match[1]} {heading}."))
    return [*contents, *lines]
