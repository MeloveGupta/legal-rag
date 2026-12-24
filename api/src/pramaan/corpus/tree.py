"""Builds an Act's tree from the lines of its official PDF.

The layout is the one India Code uses: an "Arrangement of Sections", then the Act, in which each
section opens with "12. Heading.—" and carries (1), (a), (i) and (A) below it.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Document, Line
from pramaan.law import ContentsEntry, Provision, ProvisionKind, ProvisionStatus

_DASH = "\u2012\u2013\u2014\u2015-"  # every dash that printers have used
_MARK = re.compile(f"{MARK_OPEN}([^{MARK_CLOSE}]*){MARK_CLOSE}")
_LEAD = rf"(?:{MARK_OPEN}[^{MARK_CLOSE}]*{MARK_CLOSE}\s*)?\[?"
_CONTENTS_TITLE = re.compile(r"^ARRANGEMENT OF (SECTIONS|ARTICLES|CLAUSES)", re.I)
_UNIT = re.compile(rf"^{_LEAD}(\d{{1,4}}[A-Z]{{0,3}})\.\s*(?=\S)")
_GROUP = re.compile(rf"^{_LEAD}(PART|CHAPTER)\s+([IVXLC]+[A-Z]{{0,2}}|\d+[A-Z]?)\b\.?(.*)$")
_SCHEDULE = re.compile(
    rf"^{_LEAD}(?:THE\s+)?(?:([A-Z]+)\s+)?(?:SCHEDULE|APPENDIX)(?:\s+([IVXLC]+|\d+|[A-Z]))?\]?\.?$"
)
_HEADING_END = re.compile(rf"\.\s*[{_DASH[:4]}]+\s*|\.\s*-+\s*(?=[A-Z(\[])")
# An omitted section reads "3. [Licences.] Omitted by ...", often without a dash.
_GONE_HEADING_END = re.compile(rf"\.?\s*\]\s*\.?\s*[{_DASH}]*\s*(?=(?:Omitted|Repealed|Rep\.)\s)")
_ENACTING = re.compile(r"^(BE it enacted|WHEREAS|An Act )", re.I)
_BRACKETED = re.compile(rf"^{_LEAD}\((\d{{1,3}}[A-Z]{{0,2}}|[a-z]{{1,5}}|[A-Z]{{1,4}})\)\s*")
_PROVISO = re.compile(rf"^{_LEAD}Provided\b")
_EXPLANATION = re.compile(rf"^{_LEAD}Explanation\s*(\d+|[IVX]+)?\s*\.?\s*[{_DASH}]+\s*", re.I)
_EXCEPTION = re.compile(rf"^{_LEAD}Exception\s*(\d+)?\s*\.?\s*[{_DASH}]+\s*", re.I)
_ILLUSTRATION = re.compile(rf"^{_LEAD}Illustrations?\s*\.?\s*[{_DASH}]*\s*$", re.I)
_GONE = re.compile(r"\b(Omitted|Repealed|Rep\.)\s+(by|ibid)", re.I)
_ORDINALS = [
    "FIRST",
    "SECOND",
    "THIRD",
    "FOURTH",
    "FIFTH",
    "SIXTH",
    "SEVENTH",
    "EIGHTH",
    "NINTH",
    "TENTH",
    "ELEVENTH",
    "TWELFTH",
]
_ROMAN = re.compile(r"^(?=[ivxlc])(c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})$")
_LEVELS = (
    ProvisionKind.SUBSECTION,
    ProvisionKind.CLAUSE,
    ProvisionKind.SUBCLAUSE,
    ProvisionKind.PARAGRAPH,
)


class ParseError(Exception):
    """The PDF does not follow the expected layout. The Act needs a closer look."""


@dataclass
class _Node:
    kind: ProvisionKind
    page: int
    slug: str = ""
    number: str | None = None
    heading: str | None = None
    words: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: ProvisionStatus = ProvisionStatus.IN_FORCE
    children: list["_Node"] = field(default_factory=list)


def parse_act(
    document: Document, act_id: str
) -> tuple[tuple[ContentsEntry, ...], tuple[Provision, ...]]:
    contents, body = _split(document.lines)
    entries = tuple(_contents(contents))
    if not entries:
        raise ParseError("The contents list has no sections.")
    root = _Builder(document.footnotes, entries).build(body)
    return entries, tuple(_freeze(node, act_id) for node in root)


def _split(lines: tuple[Line, ...]) -> tuple[list[Line], list[Line]]:
    """The body starts where the numbering returns to its first section after the contents."""
    start = next((i for i, x in enumerate(lines) if _CONTENTS_TITLE.match(x.text)), None)
    if start is None:
        raise ParseError("There is no arrangement of sections.")
    first = next((m[1] for x in lines[start:] if (m := _UNIT.match(x.text))), None)
    seen = False
    for index in range(start + 1, len(lines)):
        text = lines[index].text
        if (match := _UNIT.match(text)) and match[1] == first:
            if seen and _HEADING_END.search(" ".join(x.text for x in lines[index : index + 4])):
                begin = _opening(lines, start, index)
                return list(lines[start + 1 : begin]), list(lines[begin:])
            seen = True
    raise ParseError("The first section was not found after the contents.")


def _opening(lines: tuple[Line, ...], start: int, index: int) -> int:
    """Moves back from the first section to take in its chapter title and the preamble."""
    begin = index
    for i in range(index - 1, max(start, index - 60), -1):
        if _ENACTING.match(_MARK.sub("", lines[i].text)):
            begin = i
        if _UNIT.match(lines[i].text) or lines[i].page < lines[index].page - 1:
            break
    if begin == index:
        while begin - 1 > start and lines[begin - 1].centered and index - begin < 6:
            begin -= 1
    return begin


def _contents(lines: list[Line]) -> Iterator[ContentsEntry]:
    number, words = "", list[str]()
    for line in lines:
        text = _MARK.sub("", line.text)
        match = _UNIT.match(text)
        if match or line.centered or _GROUP.match(text) or _SCHEDULE.match(text):
            if number:
                yield ContentsEntry(number=number, heading=" ".join(words).strip(" ."))
            number, words = "", []
        if match:
            number, words = match[1], [text[match.end() :]]
        elif number:
            words.append(text)
    if number:
        yield ContentsEntry(number=number, heading=" ".join(words).strip(" ."))


class _Builder:
    def __init__(
        self, footnotes: dict[tuple[int, str], str], entries: tuple[ContentsEntry, ...]
    ) -> None:
        self.footnotes = footnotes
        self.headings = {e.number: _plain(e.heading) for e in entries}
        self.top: list[_Node] = []
        self.part: _Node | None = None
        self.group: _Node | None = None
        self.schedule: _Node | None = None
        self.unit: _Node | None = None
        self.stack: list[tuple[int, _Node]] = []
        self.aside: _Node | None = None
        self.in_illustrations = False
        self.brackets: list[bool] = []

    def build(self, lines: list[Line]) -> list[_Node]:
        for index, line in enumerate(lines):
            following = " ".join(x.text for x in lines[index : index + 4])
            self._take(line, following)
        for node in _walk(self.top):
            self._finish(node)
        return self.top

    def _take(self, line: Line, following: str) -> None:
        text = line.text
        if match := _SCHEDULE.match(text):
            count = sum(n.kind == ProvisionKind.SCHEDULE for n in self.top) + 1
            word, tail = match[1], match[2]
            ordinal = _ORDINALS.index(word) + 1 if word in _ORDINALS else None
            self.schedule = _Node(ProvisionKind.SCHEDULE, line.page, f"sch{ordinal or count}")
            self.schedule.number = tail or (str(ordinal) if ordinal else None)
            self.top.append(self.schedule)
            self._open(self.schedule)
            return
        if self.schedule is None and (match := _GROUP.match(text)):
            self._start_group(line, match)
            return
        if self.schedule is None and self._starts_section(line, following):
            self._start_section(line)
            return
        if self.unit is None:
            self._loose(line)
            return
        self._inside(line)

    def _start_group(self, line: Line, match: re.Match[str]) -> None:
        is_part = match[1] == "PART"
        kind = ProvisionKind.PART if is_part else ProvisionKind.CHAPTER
        slug = f"{'part' if is_part else 'ch'}{_group_slug(match[2])}"
        node = _Node(kind, line.page, slug, match[2], match[3].strip(" ." + _DASH) or None)
        if is_part:
            self.part = node
            self.top.append(node)
        else:
            if self.part:
                node.slug = f"{self.part.slug}/{slug}"
            (self.part.children if self.part else self.top).append(node)
        self.group = node
        self._open(None)

    def _starts_section(self, line: Line, following: str) -> bool:
        match = _UNIT.match(line.text)
        if not match:
            return False
        if line.bold:
            return True
        printed = self.headings.get(match[1])
        return bool(printed) and _plain(following[match.end() :]).startswith(str(printed)[:25])

    def _start_section(self, line: Line) -> None:
        match = _UNIT.match(line.text)
        assert match
        node = _Node(ProvisionKind.SECTION, line.page, f"s{match[1].lower()}", match[1])
        (self.group.children if self.group else self.top).append(node)
        self._open(node)
        # Keeps an opening "1[" so that its closing bracket is recognised later.
        node.words.append(line.text[: match.start(1)] + line.text[match.end() :])
        self._split_heading()

    def _open(self, unit: _Node | None) -> None:
        self.unit, self.stack, self.aside, self.in_illustrations = unit, [], None, False

    def _loose(self, line: Line) -> None:
        """Text outside any section: a chapter's title, or the words before section 1."""
        if self.group:
            heading = _MARK.sub("", line.text).strip("[] ")
            self.group.heading = " ".join(filter(None, [self.group.heading, heading]))
            return
        preamble = next((n for n in self.top if n.kind == ProvisionKind.PREAMBLE), None)
        if preamble is None:
            preamble = _Node(ProvisionKind.PREAMBLE, line.page, "preamble")
            self.top.append(preamble)
        preamble.words.append(line.text)

    def _inside(self, line: Line) -> None:
        assert self.unit
        text = line.text
        # A section's heading can wrap, so nothing below it opens until the heading has ended.
        if self.unit.kind == ProvisionKind.SECTION and not self.unit.children:
            joined = " ".join(self.unit.words)
            if self.unit.heading is None and not _heading_end(joined):
                self.unit.words.append(text)
                self._split_heading()
                return
        self._split_heading()
        self._place(text, line.page)

    def _split_heading(self) -> None:
        unit = self.unit
        if unit is None or unit.kind != ProvisionKind.SECTION or unit.heading is not None:
            return
        joined = " ".join(unit.words)
        if end := _heading_end(joined):
            unit.heading = _MARK.sub("", joined[: end.start()]).strip("[] ")
            marks = "".join(m[0] for m in _MARK.finditer(joined[: end.start()]))
            opening = "[" * joined[: end.end()].count("[")
            closing = "]" * joined[: end.end()].count("]")
            # Balanced brackets belong to the heading. An open one closes later, in the text.
            unit.words = [marks + ("" if len(opening) == len(closing) else opening + closing)]
            self._place(joined[end.end() :], unit.page)

    def _place(self, text: str, page: int) -> None:
        """Puts one line where it belongs: a new child, or more words for the last one."""
        assert self.unit
        for pattern, kind in (
            (_PROVISO, ProvisionKind.PROVISO),
            (_EXPLANATION, ProvisionKind.EXPLANATION),
            (_EXCEPTION, ProvisionKind.EXCEPTION),
        ):
            if match := pattern.match(text):
                number = match[1] if match.lastindex else None
                parent = self.stack[-1][1] if self.stack else self.unit
                rest = text if kind == ProvisionKind.PROVISO else text[match.end() :]
                self.aside = self._child(parent, kind, page, number, kind.value, rest)
                self.in_illustrations = False
                return
        if _ILLUSTRATION.match(text):
            self.in_illustrations, self.aside = True, None
            return
        match = _BRACKETED.match(text)
        if self.in_illustrations and match and match[1][0].isdigit():
            self.in_illustrations, self.aside = False, None
        if self.in_illustrations:
            parent = self.unit
            if match:
                rest = text[match.end() :]
                self.aside = self._child(
                    parent, ProvisionKind.ILLUSTRATION, page, match[1], "illustration", rest
                )
            elif self.aside is None:
                self.aside = self._child(
                    parent, ProvisionKind.ILLUSTRATION, page, None, "illustration", text
                )
            else:
                self.aside.words.append(text)
            return
        # A clause such as "(a)" inside an explanation belongs to it, but "(2)" starts afresh.
        if match and not (self.aside and not match[1][0].isdigit()):
            self._bracketed(match, text, page)
            return
        (self.aside or (self.stack[-1][1] if self.stack else self.unit)).words.append(text)

    def _bracketed(self, match: re.Match[str], text: str, page: int) -> None:
        assert self.unit
        level = self._level(match[1])
        while self.stack and self.stack[-1][0] >= level:
            self.stack.pop()
        parent = self.stack[-1][1] if self.stack else self.unit
        lead, rest = text[: match.start(1) - 1], text[match.end() :]
        node = self._child(parent, _LEVELS[level], page, match[1], "", "")
        node.words.append(lead)
        self.stack.append((level, node))
        self.aside = None
        if _BRACKETED.match(rest):
            self._place(rest, page)
        else:
            node.words.append(rest)

    def _level(self, number: str) -> int:
        """(1) is level 0, (a) 1, (i) 2, (A) 3. "(i)" after "(h)" is a letter, not a numeral."""
        if number[0].isdigit():
            return 0
        if number.isupper():
            return 3
        if not _ROMAN.match(number):
            return 1
        last = next((n.number or "" for lv, n in reversed(self.stack) if lv == 1), None)
        if last is None:
            return 2 if number == "i" and self.stack else 1 if len(number) == 1 else 2
        follows = len(number) == 1 and ord(number) == ord(last[0]) + 1
        open_numerals = any(lv == 2 for lv, _ in self.stack)
        return 1 if follows and not (open_numerals and number != "i") else 2

    def _child(
        self,
        parent: _Node,
        kind: ProvisionKind,
        page: int,
        number: str | None,
        word: str,
        text: str,
    ) -> _Node:
        taken = {c.slug for c in parent.children}
        slug = f"{word}-{number.lower()}" if word and number else (number or "").lower()
        if not slug:
            slug = f"{word}-{sum(c.kind == kind for c in parent.children) + 1}"
        base, extra = slug, 2
        while slug in taken:
            slug, extra = f"{base}-{extra}", extra + 1
        node = _Node(kind, page, slug, number)
        node.words.append(text)
        parent.children.append(node)
        return node

    def _finish(self, node: _Node) -> None:
        """Lifts footnote marks and amendment brackets out of the words."""
        raw = " ".join(w for w in node.words if w)
        out: list[str] = []
        position = 0
        after_mark = False
        while position < len(raw):
            if match := _MARK.match(raw, position):
                note = self.footnotes.get((node.page, match[1])) or self.footnotes.get(
                    (node.page + 1, match[1])
                )
                if note:
                    node.notes.append(note)
                position, after_mark = match.end(), True
                continue
            char = raw[position]
            position += 1
            if char == "[":
                self.brackets.append(after_mark)
                if after_mark:
                    after_mark = False
                    continue
            elif char == "]" and self.brackets and self.brackets.pop():
                continue
            if char != " ":
                after_mark = False
            out.append(char)
        text = re.sub(r"\s+", " ", "".join(out)).strip()
        if node.kind in {ProvisionKind.SECTION} and _GONE.search(text) and len(text) < 400:
            node.status = (
                ProvisionStatus.REPEALED
                if _GONE.search(text)[1].lower().startswith("rep")  # type: ignore[index]
                else ProvisionStatus.OMITTED
            )
        node.words = [text] if text else []


def _walk(nodes: list[_Node]) -> Iterator[_Node]:
    for node in nodes:
        yield node
        yield from _walk(node.children)


def _heading_end(text: str) -> re.Match[str] | None:
    return _GONE_HEADING_END.search(text) or _HEADING_END.search(text)


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _MARK.sub("", text).lower())


def _group_slug(number: str) -> str:
    """Chapter "VIIA" becomes "7a"."""
    if number[0].isdigit():
        return number.lower()
    for cut in range(len(number), 0, -1):
        roman = number[:cut].lower()
        if _ROMAN.match(roman):
            values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
            total = 0
            for here, after in zip(roman, [*roman[1:], ""], strict=True):
                total += -values[here] if values.get(after, 0) > values[here] else values[here]
            return f"{total}{number[cut:].lower()}"
    return number.lower()


def _freeze(node: _Node, parent: str) -> Provision:
    container = node.kind in {ProvisionKind.PART, ProvisionKind.CHAPTER}
    identity = f"{parent.split('/')[0] if container else parent}/{node.slug}"
    # Sections are unique in an Act, so their ids leave the chapter out.
    base = parent.split("/")[0] if container else identity
    return Provision(
        id=identity,
        kind=node.kind,
        number=node.number,
        heading=node.heading,
        text=" ".join(node.words),
        pdf_page=node.page,
        status=node.status,
        amendment_notes=tuple(node.notes),
        children=tuple(_freeze(child, base) for child in node.children),
    )
