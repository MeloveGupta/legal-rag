"""Builds an Act's tree from the lines of its official PDF.

The layout is the one India Code uses: an "Arrangement of Sections", then the Act, in which each
section opens with "12. Heading.—" and carries (1), (a), (i) and (A) below it. The arrangement
guides the parse, because the body also quotes sections of other Acts and of State amendments.
"""

import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from itertools import count
from pathlib import Path

from pramaan.corpus.pages import MARK_CLOSE, MARK_OPEN, Document, Line
from pramaan.corpus.tables import CELL, ROW
from pramaan.law import ContentsEntry, Provision, ProvisionKind, ProvisionStatus

_DASH = "\u2012\u2013\u2014\u2015-"  # every dash that printers have used
_MARK = re.compile(f"{MARK_OPEN}([^{MARK_CLOSE}]*){MARK_CLOSE}")
_BARE_MARK = re.compile(f"{MARK_OPEN}([^:{MARK_CLOSE}]*){MARK_CLOSE}")  # its page is not in it
_LEAD = rf"(?:{MARK_OPEN}[^{MARK_CLOSE}]*{MARK_CLOSE}\s*|\[\s*|[.*])*"
_CONTENTS_TITLE = re.compile(
    r"^\W*(ARR\w*MENTS?\s*(OF)?\s*(THE\s*)?(SECTI?ONS?|ARTICLES|CLAUSES|RULES)|CONTENTS\W*$)", re.I
)
_UNIT = re.compile(rf"^{_LEAD}(\d{{1,3}}(?:-?[A-Z]{{1,3}})?)(?![\w)])\s*(\.?)\s*(?=\S)")
_ODD_UNIT = re.compile(rf"^{_LEAD}(?:\((\d{{1,3}}[A-Z]{{0,2}})\)|([IVXLC]+)\.)\s*(?=\S)")
_RANGE = re.compile(
    rf"^{_LEAD}(\d{{1,3}}[A-Z]{{0,2}})\s*(?:to|and|[{_DASH}])\s*(\d{{1,3}}[A-Z]{{0,2}})\s*\."
)
_GROUP = re.compile(
    rf"^{_LEAD}(PART|CHAP[A-Z]{{2,3}})[\s.]*([IVXLC]+(?:-?[A-Z]{{1,2}})?|\d+[A-Z]?)\b[\s.\]]*(.*)$"
)
_SCHEDULE = re.compile(
    rf"^{_LEAD}(?:THE\s+)?(?:([A-Z]+)\s+)?(?:SCH[EU]DULE|APPENDIX)"
    rf"(?:\s*[{_DASH}]?\s*([IVXLC]+|\d+|[A-Z]))?[\s.\]]*(?: TO THE .*|{_LEAD}[{_DASH}][A-Z ]+)?$"
)
_GONE_SCHEDULE = re.compile(
    rf"^{_LEAD}(?:THE\s+)?(?:([A-Z]+)\s+)?SCHEDULE\b[^\]]*\]\W*(?:Omitted|Rep)", re.I
)
_ORDER = re.compile(rf"^{_LEAD}ORDER\s+([IVXLC]+(?:-?[A-Z]|\s[A-Z](?=\W*$))?)\b[\s.\]]*(.*)$")
_STATE_AMENDMENT = re.compile(rf"^{_LEAD}STATE AME\w+\W*$", re.I)  # misspelt in a few Acts
# Some State amendments are printed under the State's name alone.
_STATE_NAME = re.compile(
    rf"^{_LEAD}(?:(?:and|&|,|Andhra Pradesh|Arunachal Pradesh|Assam|Bihar|Chhattisgarh|Delhi|Goa"
    r"|Gujarat|Haryana|Himachal Pradesh|Jammu|Kashmir|Ladakh|Jharkhand|Karnataka|Kerala"
    r"|Madhya Pradesh|Maharashtra|Manipur|Meghalaya|Mizoram|Nagaland|Orissa|Odisha|Puducherry"
    r"|Pondicherry|Punjab|Rajasthan|Sikkim|Tamil Nadu|Telangana|Tripura|Union territory of"
    r"|Uttar Pradesh|Uttarakhand|Uttaranchal|West Bengal)\s*)+(?:\(UTs?\))?[\W_]*$",
    re.I,
)
# Notes on the original Bill, or the rules made under the Act, are printed after some Acts.
_APPENDED = re.compile(
    r"^[\W_]*(?i:(THE )?STATEMENTS?( OF)? OBJECT)|^THE [^a-z]*\bRULES, \d{4}\W*$"
)
_HEADING_END = re.compile(rf"\.\s*[\u201d\"\u2019\])]*\s*[{_DASH[:4]}]+\s*|\.\s*-+\s*(?=[A-Z(\[])")
# An omitted section reads "3. [Licences.] Omitted by ...", often without a dash.
_GONE_HEADING_END = re.compile(
    rf"\.?\s*\]\s*\.?\s*[{_DASH}]*\s*(?=[\[(]?\s*(?i:Omitted|Repealed|Rep\.),?\s*(?:by|ibid))"
)
_GONE = re.compile(r"\b(Omitted|Repealed|Rep\.),?\s*(by|ibid)", re.I)
_RUNNING_HEAD = re.compile(
    r"^(\d+ THE CONSTITUTION OF INDIA|THE CONSTITUTION OF INDIA \d+|(\([ivxl]+\) )?Contents"
    r"|Contents \([ivxl]+\)|ARTICLES|\((Part|[A-Z][a-z]+ Schedule|Appendix)\b.*\)?)$"
)
# The Constitution's lists number their omitted entries without a dot: "36* * * * *".
_OMITTED_ENTRY = re.compile(rf"^{_LEAD}(\d{{1,3}})\s*(?=\*)")
_PART = re.compile(r"^PART ([A-Z])$")  # of a schedule
# "B.\u2014Salaries" and, below it, "1.\u2014Legal representatives".
_LETTERED_HEADING = re.compile(r"^(?:\d{1,2}|[A-Z])\. ?\u2014\s*(?=[A-Z])")
_TABLE_NOTE = re.compile(rf"^({_LEAD})Notes?\s*(\d+)?\s*[.:]\s*\u2014?\s*")
_LIST = re.compile(rf"^{_LEAD}(?:List ([IVX]+)\s*[{_DASH}]\s*\S|([IVX]+)\. THE [A-Z ]+$)")
# Paragraph numbers with a footnote mark run into them: "{214}. Appointment", "1[20.] Meghalaya".
_RAISED_NUMBER = re.compile(rf"^({MARK_OPEN}\d)(\d{{1,2}}){MARK_CLOSE}\. (?=[A-Z])")
_LOWERED_MARK = re.compile(rf"^(\d)(?=\[(?:{MARK_OPEN}\d+{MARK_CLOSE}\[)?\d+\.)")
_ENACTING = re.compile(r"^(BE it enacted|WE, THE PEOPLE|WHEREAS|Preamble|An Act )", re.I)
_QUOTES = ("\u201c", "\u2018", '"', "'")
_DEFINED = re.compile(r"\(([a-z]{1,3})\)\s*[\u201c\u2018\"']")
# How a line ends when a list follows it, and when the next line only finishes a reference.
_OPENS_LIST = ("\u2014", "\u2013", "\u2015", ":", "-", "namely")
_REFERENCE = re.compile(
    r"\b(section|clause|paragraph|rule|item|entry|regulation|under|of|in)s?"
    r"( ?\(\w+\),?( and| or| to)?)*[\s\]]*$",
    re.I,
)
_MORE_REFERENCES = re.compile(r"(\(\w+\))*([,;.)\]]|(and|or)\b|to (\(|\d)|$)")
_BRACKETED = re.compile(rf"^{_LEAD}\((\d{{1,3}}[A-Z]{{0,2}}|[a-z]{{1,5}}|[A-Z]{{1,4}})\)\s*")
_PROVISO = re.compile(rf"^{_LEAD}Provided\b")
_EXPLANATION = re.compile(rf"^{_LEAD}Explanation\s*(\d+|[IVX]+)?\s*\.?\s*[:{_DASH}]+\s*", re.I)
_EXCEPTION = re.compile(rf"^{_LEAD}Exception\s*(\d+)?\s*\.?\s*[:{_DASH}]+\s*", re.I)
_ILLUSTRATION = re.compile(rf"^{_LEAD}Illustrations?\s*[.:]?\s*[{_DASH}]*\s*$", re.I)
_STARS = re.compile(r"\*(?:\s*\*){2,}")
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
_JOINED_WORDS: dict[str, str] = json.loads(
    Path(__file__).with_name("joined_words.json").read_text("utf-8")
)
_ROW_NUMBER = re.compile(rf"^{_LEAD}(\d{{1,3}}[A-Z]{{0,2}})\s*\.?[\]\s]*$")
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
    slug: str
    number: str | None = None
    heading: str | None = None
    words: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: ProvisionStatus = ProvisionStatus.IN_FORCE
    children: list["_Node"] = field(default_factory=list)
    order: int = field(default_factory=count().__next__)  # the order of reading


@dataclass(frozen=True)
class _Outline:
    """What the printed arrangement says: sections, chapters, and cross-headings."""

    entries: tuple[ContentsEntry, ...]
    groups: tuple[tuple[str, str], ...]
    headings: frozenset[str]
    rules: dict[str, dict[str, str]]  # the heading of each rule, for each order in a schedule


def parse_act(
    document: Document, act_id: str
) -> tuple[tuple[ContentsEntry, ...], tuple[Provision, ...]]:
    articles = any(line.text.strip() == "ARTICLES" for line in document.lines[:300])
    lines = tuple(_without_running_heads(document.lines)) if articles else document.lines
    contents, body = _split(lines)
    outline = _outline(contents)
    if not outline.entries:
        raise ParseError("The contents list has no sections.")
    root = _Builder(document.footnotes, outline, articles, document.titled).build(body)
    taken: set[str] = set()
    return outline.entries, tuple(_freeze(node, act_id, act_id, taken) for node in root)


def _without_running_heads(lines: tuple[Line, ...]) -> Iterator[Line]:
    """Leaves out what the Constitution repeats on each page, such as "(Part I.\u2014The Union)".

    Also leaves out Appendix I, which is an Act about the border with Bangladesh, and the notes
    under the other two, which say where they were published.
    """
    seen: Counter[int] = Counter()
    left_out = False
    note_on = 0
    for line in lines:
        seen[line.page] += 1
        if line.bold and line.centered and line.text.startswith("APPENDIX "):
            left_out = line.text == "APPENDIX I"
        elif line.text.startswith("1.Published with"):
            note_on = line.page
        elif seen[line.page] <= 4 and _RUNNING_HEAD.match(line.text):
            continue
        if not left_out and line.page != note_on:
            yield replace(line, text=_repair_number(line.text))


def _repair_number(text: str) -> str:
    text = _RAISED_NUMBER.sub(rf"\1{MARK_CLOSE}\2. ", re.sub(r"^[*-]+(?=\d+\. )", "", text))
    return _LOWERED_MARK.sub(rf"{MARK_OPEN}\1{MARK_CLOSE}", text)


def names_act(document: Document, title: str) -> bool:
    """Whether the first pages carry the Act's name. India Code has a few PDFs filed wrongly."""
    wanted = _plain(re.sub(r"^The |,? \d{4}$", "", title))
    printed = _plain(" ".join(line.text for line in document.lines if line.page <= 8))
    if wanted in printed:
        return True
    size = len(wanted)
    windows = (printed[i : i + size] for i in range(0, min(len(printed), 1500), 3))
    return any(SequenceMatcher(None, w, wanted, autojunk=False).ratio() > 0.8 for w in windows)


def _split(lines: tuple[Line, ...]) -> tuple[list[Line], list[Line]]:
    """The body starts where the numbering returns to its first section after the contents."""
    start = next((i for i, x in enumerate(lines) if _CONTENTS_TITLE.match(x.text)), None)
    if start is None:
        raise ParseError("There is no arrangement of sections.")
    first = next((m[1] for x in lines[start:] if (m := _UNIT.match(x.text)) and m[2]), None)
    heading = ""
    for index in range(start + 1, len(lines)):
        match = _UNIT.match(lines[index].text)
        odd = _ODD_UNIT.match(lines[index].text) if first == "1" and heading else None
        if (
            odd
            and (odd[1] or odd[2]) in {"1", "I"}
            and _similar(lines[index].text[odd.end() :], heading)
        ):
            begin = _opening(lines, start, index)
            return list(lines[start + 1 : begin]), list(lines[begin:])
        if match and match[1] == first:
            rest = " ".join(x.text for x in lines[index : index + 5])[match.end() :]
            opens = _similar(rest, heading) or (
                lines[index].bold and _plain(rest)[:10] == _plain(heading)[:10] == "shorttitle"
            )
            if heading and ((opens and _heading_end(rest)) or _GONE.search(rest[:250])):
                begin = _opening(lines, start, index)
                return list(lines[start + 1 : begin]), list(lines[begin:])
            heading = heading or lines[index].text[match.end() :]
    raise ParseError("The first section was not found after the contents.")


def _opening(lines: tuple[Line, ...], start: int, index: int) -> int:
    """Moves back from the first section to take in its chapter title and the preamble."""
    begin = index
    for i in range(index - 1, max(start, index - 80), -1):
        if _ENACTING.match(_plain_marks(lines[i].text)):
            begin = i
        unit = _UNIT.match(lines[i].text)
        if (unit and unit[2]) or lines[i].page < lines[index].page - 1:
            break
    if begin == index:
        while begin - 1 > start and lines[begin - 1].centered and index - begin < 6:
            begin -= 1
    return begin


def _outline(lines: list[Line]) -> _Outline:
    entries: list[ContentsEntry] = []
    groups: list[tuple[str, str]] = []
    headings: set[str] = set()
    number, words = "", list[str]()
    in_schedule = False
    rules: dict[str, dict[str, str]] = {}
    order: dict[str, str] | None = None

    def close() -> None:
        nonlocal number, words
        if number:
            heading = " ".join(words).replace("].", "]").strip(" .")
            entry = ContentsEntry(number=number, heading=heading)
            if entry not in entries[-1:]:  # a few lists print the same line twice
                entries.append(entry)
        number, words = "", []

    for line in lines:
        text = _plain_marks(line.text).strip()
        unit = _UNIT.match(text)
        group = _GROUP.match(text)
        if unit and unit[2]:
            close()
            # A schedule's own rules can be listed too, numbered from 1 again.
            last = _order_key(entries[-1].number) if entries else (0, "")
            in_schedule = in_schedule and _order_key(unit[1]) <= last
            if not in_schedule:
                number, words = _tidy(unit[1]), [text[unit.end() :]]
            elif order is not None:
                order[_tidy(unit[1])] = text[unit.end() :]
        elif match := _ORDER.match(text):
            close()
            order = rules.setdefault(_group_slug(re.sub(r"[-\s]", "", match[1])), {})
        elif group or _SCHEDULE.match(text) or "SCHEDULE" in text:
            close()
            in_schedule = in_schedule or "SCHEDULE" in text
            if group and not in_schedule:
                groups.append((_group_word(group[1]), _group_slug(group[2])))
        elif number and not line.centered and not text.isupper():
            words.append(text)
        else:
            if line.centered or text.isupper():
                close()
            headings.add(_plain(text))
    close()
    long = frozenset(h for h in headings if len(h) > 3)
    return _Outline(tuple(entries), tuple(groups), long, rules)


class _Builder:
    def __init__(
        self,
        footnotes: dict[tuple[int, str], str],
        outline: _Outline,
        articles: bool = False,
        titled: bool = False,
    ) -> None:
        # The Constitution has articles, and calls "(1)" a clause and "(a)" a sub-clause.
        self.unit_kind = ProvisionKind.ARTICLE if articles else ProvisionKind.SECTION
        self.titled = titled  # paragraphs in schedules have headings, and parts of their own
        self.levels = _LEVELS[1:] + _LEVELS[-1:] if articles else _LEVELS
        self.footnotes = footnotes
        self.entries = outline.entries
        self.groups = list(outline.groups)
        self.outer = outline.groups[0][0] if outline.groups else "PART"
        self.headings = outline.headings
        self.rules = outline.rules
        self.at = -1  # index of the contents entry being read
        self.current = "0"
        self.skipping = False  # inside a State amendment, which is not part of the central Act
        self.top: list[_Node] = []
        self.outer_group: _Node | None = None
        self.titled_group: _Node | None = None  # the part or chapter that holds the headings
        self.list: _Node | None = None  # one of the lists in the Seventh Schedule
        self.group: _Node | None = None
        self.schedule: _Node | None = None
        self.order: _Node | None = None
        self.entry = ""
        self.unit: _Node | None = None
        self.stack: list[tuple[int, _Node]] = []
        self.aside: _Node | None = None
        self.before_section = False  # whether only headings stand between here and a section
        self.listed = ""  # the last clause number inside the aside, which stays in its text
        self.illustration: str | None = None  # number of the last one, "" before the first
        self.asides: list[_Node] = []  # provisos and the like since the last clause
        self.brackets: list[bool] = []
        self.tables: list[tuple[_Node, _Node, _Node]] = []  # with the sub-section and the clause
        self.table: _Node | None = None  # the table being read, unless it is a whole schedule
        self.in_table = False  # whether the last line was a row of a table

    def build(self, lines: list[Line]) -> list[_Node]:
        for index, line in enumerate(lines):
            finished = self.at == len(self.entries) - 1
            if finished and _stands_alone(line) and _APPENDED.search(line.text):
                break
            following = " ".join(x.text for x in lines[index : index + 5])
            text = _BARE_MARK.sub(rf"{MARK_OPEN}{line.page}:\1{MARK_CLOSE}", line.text)
            reach = 4 if line.centered else 2
            self.before_section = self._section_is_near(lines[index + 1 : index + reach])
            self._take(line, text, following)
            self.in_table = line.row
        for table, parent, inner in self.tables:
            place = parent.children.index(table)
            if any(node.order > table.order for node in _walk(parent.children[:place])):
                parent.children.remove(table)  # the clause went on after its table
                inner.children.insert(sum(n.order < table.order for n in inner.children), table)
        for node in _walk(self.top):
            self._finish(node)
        return self.top

    def _section_is_near(self, lines: list[Line]) -> bool:
        ahead = self.entries[self.at + 1 : self.at + 2]
        for line in lines:
            if match := _UNIT.match(line.text):
                return bool(ahead) and _tidy(match[1]) == ahead[0].number
            if not line.centered:
                return False
        return False

    def _take(self, line: Line, text: str, following: str) -> None:
        if line.row:
            self._take_row(line, text)
            return
        self.table = None
        if (self.titled and line.text == "TABLE") or self._take_note(line, text):
            return
        in_section = self.unit is not None and self.schedule is None
        if _STATE_AMENDMENT.match(text) or (
            line.bold and in_section and _STATE_NAME.match(line.text)
        ):
            self.skipping = True
            return
        if self._start_schedule(line, text):
            return
        if self.schedule:
            # A few Acts print a schedule in the middle, before their last sections.
            ahead = self.entries[self.at + 1 : self.at + 2]
            unit = _UNIT.match(line.text)
            if (
                ahead
                and unit
                and line.bold
                and _tidy(unit[1]) == ahead[0].number
                and _similar(following[unit.end() :], ahead[0].heading)
            ):
                self.schedule = None
                self._start_section(line, text, following)
                return
            if self.skipping and (_ORDER.match(text) or self._starts_rule(line, text, following)):
                self.skipping = False
            if not self.skipping:
                self._in_schedule(line, text, following)
            return
        if self._start_group(line, text) or self._start_section(line, text, following):
            return
        if self.skipping:
            return
        if self._start_heading(line, text):
            return
        if self.unit is None:
            self._loose(line, text)
        else:
            self._inside(line, text)

    # Containers

    def _start_schedule(self, line: Line, text: str) -> bool:
        if self.at < len(self.entries) - 3:
            return False
        match = _SCHEDULE.match(text.upper() if line.centered else text)
        gone = _GONE_SCHEDULE.match(text)
        found = match or gone
        if not found:
            return False
        word = (found[1] or "").upper()
        ordinal = _ORDINALS.index(word) + 1 if word in _ORDINALS else None
        tail = match[2] if match else None
        if word and not ordinal:
            return False
        articles = self.unit_kind == ProvisionKind.ARTICLE
        prefix = "app" if articles and "APPENDIX" in text else "sch"
        slug = f"{prefix}{ordinal or (_group_slug(tail) if tail else 1)}"
        if any(n.slug == slug for n in self.top):
            return True  # a running header, or a State's version of the schedule
        self.schedule, self.list = _Node(ProvisionKind.SCHEDULE, line.page, slug), None
        self.schedule.number = tail or (str(ordinal) if ordinal else None)
        self.top.append(self.schedule)
        self.order, self.entry, self.skipping = None, "", False
        self._open(self.schedule)
        if gone:
            self.schedule.status = ProvisionStatus.OMITTED
            self.schedule.words.append(text)
        return True

    def _start_group(self, line: Line, text: str) -> bool:
        match = _GROUP.match(text)
        if not match:
            return False
        word = _group_word(match[1])
        key = (word, _group_slug(match[2]))
        if key in self.groups[:3]:
            del self.groups[: self.groups.index(key) + 1]
        elif self.skipping or not line.centered:
            return False
        is_part = word == "PART"
        kind = ProvisionKind.PART if is_part else ProvisionKind.CHAPTER
        slug = f"{'part' if is_part else 'ch'}{key[1]}"
        inner = self.outer_group if word != self.outer else None
        node = _Node(kind, line.page, slug, match[2])
        node.heading = _plain_marks(match[3]).strip(" .[]" + _DASH) or None
        (inner.children if inner else self.top).append(node)
        if word == self.outer:
            self.outer_group = node
        self.group = node
        self.skipping = False
        self._open(None)
        return True

    def _start_heading(self, line: Line, text: str) -> bool:
        """A cross-heading such as "Of theft", which groups sections but has no number."""
        plain = _plain(text)
        if self.unit is None or _BRACKETED.match(text):
            return False
        # The contents can word a heading differently, so its place in the text also counts.
        words = _plain_marks(text).strip("[] ")
        placed = self.before_section and words[:1].isupper() and words[-1] not in ".:;,"
        if self.titled and _LETTERED_HEADING.match(words):
            placed = True
        if not placed and plain not in self.headings:
            return False
        # The last words of a sentence can match too: "... the Data Protection Board of India."
        # A side note inside a section also matches, but its text follows: "Compensation.— ...".
        if (
            text[-1] in _DASH
            or not (line.centered or line.bold or placed)
            or not self._sentence_is_over()
        ):
            return False
        self._add_heading(line, _plain_marks(text).strip("[] "))
        return True

    def _add_heading(self, line: Line, heading: str) -> None:
        if not (self.group and self.group.kind == ProvisionKind.HEADING):
            self.titled_group = self.group
        parent = self.titled_group
        number = 1 + sum(n.kind == ProvisionKind.HEADING for n in _walk(self.top))
        node = _Node(ProvisionKind.HEADING, line.page, f"heading-{number}")
        node.heading = heading
        (parent.children if parent else self.top).append(node)
        self.group = node
        self._open(None)

    def _sentence_is_over(self) -> bool:
        node = self.aside or (self.stack[-1][1] if self.stack else self.unit)
        words = _plain_marks(_join(node.words)).strip(" ]*") if node else ""
        return not words or words[-1] in ".:;\u201d" or words.endswith("ibid")

    def _open(self, unit: _Node | None) -> None:
        self.unit, self.stack, self.aside, self.illustration = unit, [], None, None
        self.asides = []

    def _loose(self, line: Line, text: str) -> None:
        """Text outside any section: a chapter's title, or the words before section 1."""
        if self.group:
            heading = _plain_marks(text).strip("[] ")
            if self.titled and _LETTERED_HEADING.match(heading):
                self._add_heading(line, heading)
                return
            # "PART III", "FUNDAMENTAL RIGHTS" and then "General", which heads the first articles.
            split = self.titled or self.unit_kind == ProvisionKind.ARTICLE
            if split and (self.group.heading or "").isupper() and not heading.isupper():
                self._add_heading(line, heading)
                return
            self.group.heading = " ".join(filter(None, [self.group.heading, heading]))
            return
        preamble = next((n for n in self.top if n.kind == ProvisionKind.PREAMBLE), None)
        if preamble is None:
            preamble = _Node(ProvisionKind.PREAMBLE, line.page, "preamble")
            self.top.append(preamble)
        preamble.words.append(text)

    # Sections

    def _start_section(self, line: Line, text: str, following: str) -> bool:
        if (match := _RANGE.match(text)) and _GONE.search(following):
            numbers = [e.number for e in self.entries[self.at + 1 :]]
            if match[1] in numbers and match[2] in numbers:
                for number in numbers[numbers.index(match[1]) : numbers.index(match[2]) + 1]:
                    self._add_section(line, number)
                    assert self.unit
                    self.unit.heading, self.unit.words = "", [text[match.end() :]]
                return True
        unit = _UNIT.match(text)
        if not unit:
            return self._start_oddly_numbered(line, text, following)
        rest = following[_after_number(line.text) :]
        found = self._section_number(_tidy(unit[1]), bool(unit[2]), line.bold, rest)
        if found is None:
            return False
        self._add_section(line, found)
        assert self.unit
        # Keeps an opening "1[" so that its closing bracket is recognised later.
        self.unit.words.append(text[: unit.start(1)] + text[unit.end() :])
        self._split_heading(line.page)
        return True

    def _start_oddly_numbered(self, line: Line, text: str, following: str) -> bool:
        """Old Acts number their sections "IV.", and a few newer ones print "(121A)"."""
        match = _ODD_UNIT.match(text)
        ahead = self.entries[self.at + 1 : self.at + 2]
        if not match or not ahead:
            return False
        number = match[1] or str(_roman_value(match[2].lower()))
        opening = _ODD_UNIT.match(_plain_marks(following))
        heading = _plain_marks(following)[opening.end() if opening else 0 :]
        if number != ahead[0].number or not _similar(heading, ahead[0].heading):
            return False
        self._add_section(line, number)
        assert self.unit
        self.unit.words.append(text[: match.start()] + text[match.end() :])
        self._split_heading(line.page)
        return True

    def _add_section(self, line: Line, number: str) -> None:
        prefix = "s" if self.unit_kind == ProvisionKind.SECTION else "art"
        node = _Node(self.unit_kind, line.page, f"{prefix}{number.lower()}", number)
        (self.group.children if self.group else self.top).append(node)
        ahead = [e.number for e in self.entries[self.at + 1 :]]
        if number in ahead:
            self.at += 1 + ahead.index(number)
        self.current, self.skipping = number, False
        self._open(node)

    def _section_number(self, number: str, dot: bool, bold: bool, rest: str) -> str | None:
        """Decides whether a line that starts with a number starts a section, and which one."""
        end = _heading_end(rest)
        printed = rest[: end.start()] if end else rest
        ahead = self.entries[self.at + 1 :]
        index = next((i for i, e in enumerate(ahead) if e.number == number), None)
        if index is not None:
            if (dot or not index) and _similar(printed, ahead[index].heading):
                return number
            if dot and index < 4 and _GONE.search(rest[:250]) and not (index and self.skipping):
                return number
            if not dot or not end:
                return None
            if index == 0 and not self.skipping:
                return number
            return number if bold and not self.skipping and index < 5 else None
        if ahead and dot and _GONE.search(rest[:250]) and ahead[0].number.endswith(number):
            return ahead[0].number  # the first digit is missing
        # The number may be misprinted. The heading then still matches the next section's.
        exact = dot and bool(ahead) and _plain(printed) == _plain(ahead[0].heading)
        if ahead and end and (exact or (bold and _similar(printed, ahead[0].heading))):
            return ahead[0].number
        if not (dot and bold and end) or self.skipping:
            return None
        # A section that the contents list forgot, such as 8B between 8A and 9.
        limit = _order_key(ahead[0].number) if ahead else (_order_key(self.current)[0] + 2, "")
        return number if _order_key(self.current) < _order_key(number) < limit else None

    def _inside(self, line: Line, text: str) -> None:
        assert self.unit
        # A heading can wrap, so nothing below the section opens until the heading has ended.
        if self.unit.kind in {self.unit_kind, ProvisionKind.RULE}:
            if self.unit.heading is None and len(self.unit.words) < 6:
                self.unit.words.append(text)
                self._split_heading(line.page)
                return
            if self.unit.heading is None:
                self.unit.heading = ""
        self._place(text, line.page)

    def _split_heading(self, page: int) -> None:
        unit = self.unit
        if unit is None or unit.heading is not None:
            return
        joined = _join(unit.words)
        if end := _heading_end(joined):
            before = joined[: end.end()]
            unit.heading = _plain_marks(joined[: end.start()]).replace("[", "").strip("] ")
            marks = "".join(m[0] for m in _MARK.finditer(before))
            # Balanced brackets belong to the heading. An open one closes later, in the text.
            unit.words = [marks + "[" * max(0, before.count("[") - before.count("]"))]
            self._place(joined[end.end() :], page)

    # Schedules

    def _starts_rule(self, line: Line, text: str, following: str) -> bool:
        """Whether a line starts the order's next rule: by its listed heading, or by its looks."""
        unit = _UNIT.match(text)
        if not (self.order and unit and unit[2]):
            return False
        number = _tidy(unit[1])
        last = _order_key(self.entry or "0")
        rest = following[_after_number(line.text) :]
        listed = self.rules.get(self.order.slug[1:], {}).get(number)
        if listed and last < _order_key(number) and _similar(rest, listed):
            return True
        if _similar(rest, listed or "") or last >= _order_key(number):
            return False
        near = _order_key(number) <= (last[0] + 1, "ZZ")
        return near and line.bold and not self.skipping and _heading_end(rest) is not None

    def _take_row(self, line: Line, text: str) -> None:
        """A row of a table. When a schedule is a table, "2. | ..." is its entry 2."""
        assert self.unit
        holder = self.list or self.schedule
        if holder is not self.unit:
            if not self.table:
                # Cited as "section 393(1) [Table: Sl. No. 3]", even after clause (d).
                parent = self.stack[0][1] if self.stack and self.stack[0][0] == 0 else self.unit
                self.table = self._child(parent, ProvisionKind.TABLE, line.page, None, "table", "")
                inner = self.stack[-1][1] if self.stack else self.unit
                self.tables.append((self.table, parent, inner))
            self.table.words += [ROW.strip(), text] if self.in_table else [text]
            return
        number, _, rest = text.partition(CELL)
        entries = [n for n in holder.children if n.kind == ProvisionKind.ENTRY]
        if match := _ROW_NUMBER.match(number):
            entry = _Node(ProvisionKind.ENTRY, line.page, match[1].lower(), match[1])
            entry.words = [_lead_only(number), rest]
            holder.children.append(entry)
            self.entry = match[1]
        elif entries:
            entries[-1].words += [ROW.strip(), rest]
        else:
            holder.words += [ROW.strip(), text] if self.in_table else [text]

    def _take_note(self, line: Line, text: str) -> bool:
        """Notes under a table, such as "Note 2.\u2014For the purposes of Sl. No. 7, ..."."""
        match = _TABLE_NOTE.match(text)
        if not self.titled or not match or not self.unit:
            return False
        number = " ".join(filter(None, ["Note", match[2]]))
        slug = number.lower().replace(" ", "-")
        rest = match[1] + text[match.end() :]
        holder = self.list or self.schedule
        if holder:
            note = _Node(ProvisionKind.ENTRY, line.page, slug, number, words=[rest])
            holder.children.append(note)
            self._open(note)
        else:
            above = self.stack[0][1] if self.stack and self.stack[0][0] == 0 else self.unit
            kind = ProvisionKind.EXPLANATION
            self.aside = self._child(above, kind, line.page, number, "", rest)
            self.aside.slug = slug
            self.listed = ""
        return True

    def _in_schedule(self, line: Line, text: str, following: str) -> None:
        assert self.schedule
        if match := _ORDER.match(text):
            slug = f"o{_group_slug(re.sub(r'[-\s]', '', match[1]))}"
            self.order = _Node(ProvisionKind.ORDER, line.page, slug, match[1])
            self.order.heading = _plain_marks(match[2]).strip(" []") or None
            self.schedule.children.append(self.order)
            self.entry = ""
            self._open(None)
            return
        articles = self.unit_kind == ProvisionKind.ARTICLE
        if articles and line.centered and (match := _LIST.match(text)):
            slug = f"list{_group_slug(match[1])}" if match[1] else f"part{_group_slug(match[2])}"
            self.list = _Node(ProvisionKind.PART, line.page, slug, match[1] or match[2])
            self.list.heading = _plain_marks(text)
            self.schedule.children.append(self.list)
            self.entry = ""
            return
        if self.titled and line.centered and (match := _PART.match(text)):
            self.list = _Node(ProvisionKind.PART, line.page, f"part{match[1].lower()}", match[1])
            self.schedule.children.append(self.list)
            self.entry = ""
            self._open(self.list)
            return
        if self.titled and line.centered and _LETTERED_HEADING.match(text):
            self.schedule.words.append(text)
            return
        unit = _UNIT.match(text)
        number = _tidy(unit[1]) if unit and unit[2] else ""
        if articles and (gone := _OMITTED_ENTRY.match(text)):
            unit, number = gone, gone[1]
        last = _order_key(self.entry) if self.entry else (0, "")
        if unit and self._starts_rule(line, text, following):
            assert self.order
            rule = _Node(ProvisionKind.RULE, line.page, f"r{number.lower()}", number)
            self.order.children.append(rule)
            self.entry = number
            self._open(rule)
            rule.words.append(text[: unit.start(1)] + text[unit.end() :])
            self._split_heading(line.page)
            return
        # A gap is an omitted paragraph if the number that follows it opens a printed heading.
        # So is one that follows a row of asterisks.
        titled = line.bold and _heading_end(following)
        starred = self.unit and _STARS.search(" ".join(self.unit.words[-6:]))
        reach = 4 if articles and (titled or starred) else 1
        near = last < _order_key(number) <= (last[0] + reach, "ZZ")
        if unit and number and not self.order and near:
            entry = _Node(ProvisionKind.ENTRY, line.page, number.lower(), number)
            (self.list or self.schedule).children.append(entry)
            self.entry = number
            self._open(entry)
            words = text[: unit.start(1)] + text[unit.end() :]
            if self.titled and _heading_end(words):
                entry.words.append(words)
                self._split_heading(line.page)
            else:
                self._place(words, line.page)
            return
        if self.unit is None:
            assert self.order
            heading = _plain_marks(text).strip("[] ")
            self.order.heading = " ".join(filter(None, [self.order.heading, heading]))
            return
        self._inside(line, text)

    # Inside a section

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
                rest = text
                if kind != ProvisionKind.PROVISO:
                    rest = _lead_only(match[0]) + text[match.end() :]
                self.aside = self._child(self._base(rest), kind, page, number, kind.value, rest)
                self.asides.append(self.aside)
                self.illustration, self.listed = None, ""
                return
        if _ILLUSTRATION.match(text):
            self.illustration, self.aside = "", None
            return
        match = _BRACKETED.match(text)
        last = self.aside or (self.stack[-1][1] if self.stack else self.unit)
        if match and _REFERENCE.search(_plain_marks(_join(last.words[-2:]))):
            match = None  # "... under sub-section" wrapped before its "(2)"
        if match and self.titled and _MORE_REFERENCES.match(text[match.end() :]):
            match = None  # "... in section 92(2)(c)," wrapped before "(d), (e) or (f)"
        if self.illustration is not None:
            if match and not _follows(self.illustration, match[1]):
                self.illustration, self.aside = None, None
            else:
                self._illustrate(match, text, page)
                return
        if match and self.aside and not self._resumes(match, text):
            self.aside.words.append(text)
            self.listed = match[1]
        elif match:
            self._bracketed(match, text, page)
        else:
            last.words.append(text)

    def _illustrate(self, match: re.Match[str] | None, text: str, page: int) -> None:
        assert self.unit
        if match:
            self.illustration = match[1]
            rest = _lead_only(match[0]) + text[match.end() :]
        elif self.aside:
            self.aside.words.append(text)
            return
        else:
            rest = text
        kind = ProvisionKind.ILLUSTRATION
        number = match[1] if match else None
        self.aside = self._child(self._base(rest), kind, page, number, kind.value, rest)
        self.asides.append(self.aside)

    def _defines(self) -> bool:
        heading = (self.unit and self.unit.heading) or ""
        return heading.lower().startswith(("definition", "interpretation"))

    def _base(self, words: str) -> _Node:
        """What a proviso, explanation or illustration qualifies: the sub-section or section.

        If the list of clauses then goes on, _settle_asides moves it to the clause before.
        """
        assert self.unit
        if self._defines() and self.stack:
            return self.stack[-1][1]
        # Notes in a row stay together. "Provided" is never a note on a whole section.
        if self.asides and self.asides[-1] in self.unit.children:
            return self.unit
        if re.search(r"\bthis (section|rule)\b", words[:150]) and not _PROVISO.match(words):
            return self.unit
        return self.stack[0][1] if self.stack and self.stack[0][0] == 0 else self.unit

    def _settle_asides(self, parent: _Node) -> None:
        """A new clause under ``parent`` shows that the asides before it belong to the last one."""
        above = [self.unit, *(n for _, n in self.stack)]
        clause = next((c for c in reversed(parent.children) if c.kind in _LEVELS), None)
        for aside in self.asides if clause else []:
            for holder in above:
                if holder and clause and aside in holder.children:
                    holder.children.remove(aside)
                    clause.children.append(aside)

    def _resumes(self, match: re.Match[str], text: str) -> bool:
        """After a proviso to clause (b), "(c)" carries on the list that the proviso broke."""
        assert self.aside
        number = match[1]
        if (self.aside.number or "").startswith("Note"):  # under a table, with its own list
            return number[0].isdigit()
        clauses = [n.number for level, n in self.stack if level > 0 and n.number]
        if self._defines() and text[match.end() :].startswith(_QUOTES):
            # Definitions are in alphabetical order. An explanation can hold a few of its own.
            own = _DEFINED.findall(_join(self.aside.words))
            if not (own and _follows(own[-1], number)):
                return any(number > clause for clause in clauses if clause.islower())
        words = _plain_marks(_join(self.aside.words)).rstrip(" ]")
        if self.listed and _follows(self.listed, number) and not words.endswith("."):
            return False
        if number[0].isdigit():
            return number != "1" or not words.endswith(_OPENS_LIST)
        return number not in {"a", "i", "A"} and any(_follows(n, number) for n in clauses)

    def _bracketed(self, match: re.Match[str], text: str, page: int) -> None:
        assert self.unit
        depth, level = self._level(match[1])
        del self.stack[depth:]
        parent = self.stack[-1][1] if self.stack else self.unit
        if level > 0:
            self._settle_asides(parent)
        self.asides = []
        rest = text[match.end() :]
        node = self._child(
            parent, self.levels[min(level, 3)], page, match[1], "", _lead_only(match[0])
        )
        self.stack.append((level, node))
        self.aside = None
        if _BRACKETED.match(rest):
            self._place(rest, page)
        else:
            node.words.append(rest)

    def _level(self, number: str) -> tuple[int, int]:
        """How deep a clause goes: how much of the stack stays above it, and its level.

        Usually (1) is level 0, (a) 1, (i) 2 and (A) 3. A list can also be nested the other way
        round, as in "(c) imprisonment of two descriptions, namely:— (1) rigorous; (2) simple".
        """
        words = _plain_marks(_join(self.stack[-1][1].words[-6:])).rstrip(" ]") if self.stack else ""
        starts = {"1": 0, "a": 1, "i": 2, "A": 3} | ({"I": 4} if self.titled else {})
        if number in starts and _opens_list(words):
            usual = starts[number]
            return len(self.stack), usual if usual > self.stack[-1][0] else self.stack[-1][0] + 4
        open_lists = [i for i in range(len(self.stack)) if self._goes_on(i, number)]
        if open_lists:
            # After a full stop the outer list is the one that goes on.
            at = open_lists[0] if words.endswith(".") else open_lists[-1]
            return at, self.stack[at][0]
        level = self._usual_level(number)
        return next(
            (i for i, (lv, _) in enumerate(self.stack) if lv >= level), len(self.stack)
        ), level

    def _goes_on(self, depth: int, number: str) -> bool:
        """Whether the list open at ``depth`` has ``number`` next. After "(h), (i)" it is "(j)"."""
        parent = self.stack[depth - 1][1] if depth else self.unit
        assert parent
        last = self.stack[depth][1].number or ""
        before = next((n.number or "" for n in reversed(parent.children[:-1]) if n.number), "")
        lettered = before.isalpha() and not _ROMAN.match(before) and _follows(before, last)
        if lettered and last in {"i", "v", "x"}:
            return number[0] in {chr(ord(last) + 1), last} and number != _next_roman(last)
        return _follows(last, number)

    def _usual_level(self, number: str) -> int:
        if number[0].isdigit():
            return 0
        if number.isupper():
            return 3
        if not _ROMAN.match(number) or number in {"c", "d", "l", "m"}:
            return 1
        lettered = any(lv == 1 for lv, _ in self.stack)
        numbered = any(lv == 2 for lv, _ in self.stack)
        # "(v)" after "(r)", or an inserted "(cc)", is a letter unless a numbered list is open.
        if len(set(number)) == 1 and number[0] != "i" and (len(number) > 1 or not numbered):
            return 1
        return (
            1
            if not (lettered or numbered) and number not in {"i", "ii"} and len(number) == 1
            else 2
        )

    def _child(
        self,
        parent: _Node,
        kind: ProvisionKind,
        page: int,
        number: str | None,
        word: str,
        text: str,
    ) -> _Node:
        slug = "-".join(filter(None, [word, (number or "").lower()]))
        if number is None:
            slug = f"{word}-"  # numbered at the end, because it can still move
        node = _Node(kind, page, slug, number)
        node.words.append(text)
        parent.children.append(node)
        return node

    def _finish(self, node: _Node) -> None:
        """Lifts footnote marks and amendment brackets out of the words."""
        raw = _join(node.words)
        out: list[str] = []
        position = 0
        after_mark = False
        while position < len(raw):
            if match := _MARK.match(raw, position):
                page, _, mark = match[1].partition(":")
                if note := self.footnotes.get((int(page), mark)):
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
        text = _spaced(re.sub(r"\s+", " ", _STARS.sub("", "".join(out))).strip())
        gone = _GONE.search(text[:200])
        if node.kind == self.unit_kind and gone and len(text) < 400:
            repealed = gone[1].lower().startswith("rep")
            node.status = ProvisionStatus.REPEALED if repealed else ProvisionStatus.OMITTED
        elif (node.kind == ProvisionKind.ENTRY or self.titled) and not text and "*" in raw:
            node.status = ProvisionStatus.OMITTED
        node.words = [text] if text else []


def _spaced(text: str) -> str:
    """Puts back spaces that the PDF itself leaves out, as in "thecheque". The list is reviewed."""
    return re.sub(r"[A-Za-z]{4,}", lambda m: _JOINED_WORDS.get(m[0], m[0]), text)


def _walk(nodes: list[_Node]) -> Iterator[_Node]:
    for node in nodes:
        yield node
        yield from _walk(node.children)


def _join(parts: list[str]) -> str:
    """Joins lines. A line that ends in "sub-" runs straight on to "section"."""
    out = ""
    for part in parts:
        if not part:
            continue
        glue = "" if not out or re.search(r"[a-z]-$", out) else " "
        out += glue + part
    return out


def _heading_end(text: str) -> re.Match[str] | None:
    gone, usual = _GONE_HEADING_END.search(text), _HEADING_END.search(text)
    return gone if gone and (not usual or gone.start() <= usual.start()) else usual


def _after_number(text: str) -> int:
    match = _UNIT.match(text)
    return match.end() if match else 0


def _plain_marks(text: str) -> str:
    return _MARK.sub("", text)


def _lead_only(text: str) -> str:
    """The footnote marks and brackets at the start of a label such as "1[(a)"."""
    match = re.match(_LEAD, text)
    return match[0].strip() if match else ""


def _plain(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", _plain_marks(text).lower())


def _stands_alone(line: Line) -> bool:
    letters = [c for c in line.text if c.isalpha()]
    return line.centered or sum(c.isupper() for c in letters) > 0.8 * len(letters)


def _similar(printed: str, expected: str) -> bool:
    a, b = _plain(printed), _plain(expected)
    if len(b) < 4 or b in {"omitted", "repealed"}:
        return False
    if a.startswith(b[:25]) or (len(a) > 9 and b.startswith(a)):
        return True
    return SequenceMatcher(None, a[: len(b) + 5], b, autojunk=False).ratio() > 0.8


def _tidy(number: str) -> str:
    return number.replace("-", "")


def _order_key(number: str) -> tuple[int, str]:
    match = re.match(r"(\d+)(.*)", number)
    return (int(match[1]), match[2]) if match else (0, number)


def _opens_list(words: str) -> bool:
    """Whether a list comes next. "2. IRRIGATION:" only heads the next group of the same list."""
    return words.endswith(_OPENS_LIST) and not re.search(r"[.;] \d+\. [A-Z][^.;]*$", words)


def _follows(last: str, number: str) -> bool:
    """Whether a list that reached ``last`` can go on with ``number``. "" means a new list."""
    if not last:
        return number in {"a", "i", "A", "1"}
    if len(last) <= 2 and len(number) == 1 and ord(number) == ord(last[0]) + 1:
        return True  # (i) follows (h), and also an inserted (ha)
    if len(number) == 2 and number[0] == number[1] and last == "z":
        return True
    if number[:-1] == last and number[-1] in "aA":  # an inserted clause such as (ba)
        return len(last) > 1 or not _ROMAN.match(number)
    return _next_roman(last) == number


def _next_roman(number: str) -> str | None:
    value = _roman_value(number.lower())
    if value is None:
        return None
    out = ""
    value += 1
    for size, letters in ((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv")):
        while value >= size:
            out, value = out + letters, value - size
    out += "i" * value
    return out.upper() if number.isupper() else out


def _roman_value(number: str) -> int | None:
    if not number or not _ROMAN.match(number):
        return None
    values = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
    total = 0
    for here, after in zip(number, [*number[1:], ""], strict=True):
        total += -values[here] if values.get(after, 0) > values[here] else values[here]
    return total


def _group_word(word: str) -> str:
    """Reads "CHAPER" and "CHAPTET", which some Acts print, as "CHAPTER"."""
    return word if word == "PART" else "CHAPTER"


def _group_slug(number: str) -> str:
    """Chapter "VII-A" becomes "7a"."""
    number = _tidy(number).lower()
    if number[0].isdigit():
        return number
    for cut in range(len(number), 0, -1):
        if (value := _roman_value(number[:cut])) is not None:
            return f"{value}{number[cut:]}"
    return number


def _untangle(item: _Node) -> None:
    """Makes one flat text of a schedule item whose parts ended up out of page order.

    It happens in schedules that amend other Acts, where whole sections are quoted inside an item.
    """
    parts = list(_walk([item]))
    pages = [part.page for part in parts]
    if pages == sorted(pages):
        return
    for part in sorted(parts[1:], key=lambda part: part.order):
        if part.kind in {ProvisionKind.EXPLANATION, ProvisionKind.ILLUSTRATION}:
            item.words.append(f"{part.kind.value.capitalize()}.\u2014")
        elif part.number:
            item.words.append(f"({part.number})")
        item.words += [*filter(None, [part.heading]), *part.words]
        item.notes += part.notes
    item.children = []


def _freeze(node: _Node, act_id: str, parent: str, taken: set[str]) -> Provision:
    # Sections are unique in an Act, so their ids leave the chapter out.
    alone = node.kind in {ProvisionKind.SECTION, ProvisionKind.ARTICLE, ProvisionKind.HEADING}
    base = f"{act_id if alone else parent}/{node.slug}"
    identity, extra = f"{base}1" if base.endswith("-") else base, 2
    while identity in taken:
        identity = f"{base}{extra}" if base.endswith("-") else f"{base}-{extra}"
        extra += 1
    taken.add(identity)
    if node.kind == ProvisionKind.SCHEDULE:
        for child in node.children:
            _untangle(child)
    return Provision(
        id=identity,
        kind=node.kind,
        number=node.number,
        heading=_spaced(node.heading) if node.heading else None,
        text=" ".join(node.words),
        pdf_page=node.page,
        status=node.status,
        amendment_notes=tuple(node.notes),
        children=tuple(_freeze(child, act_id, identity, taken) for child in node.children),
    )
