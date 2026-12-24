"""Finds the Acts and sections that a question names, such as "s. 302 IPC"."""

import re
from collections.abc import Iterable
from functools import cache
from typing import NamedTuple

from pramaan.contract import ActSummary
from pramaan.law import ActStatus, ProvisionKind

_KINDS = {
    "s": ProvisionKind.SECTION,
    "sec": ProvisionKind.SECTION,
    "section": ProvisionKind.SECTION,
    "sections": ProvisionKind.SECTION,
    "art": ProvisionKind.ARTICLE,
    "article": ProvisionKind.ARTICLE,
    "articles": ProvisionKind.ARTICLE,
    "r": ProvisionKind.RULE,
    "rule": ProvisionKind.RULE,
    "rules": ProvisionKind.RULE,
}
_NUMBER = r"\d+(?:-?[A-Za-z]{1,2})?\b"
_CLAUSES = r"(?:\s?\(\w{1,5}\))*"
_ITEM = rf"{_NUMBER}{_CLAUSES}"
_WITH_KIND = re.compile(
    rf"\b({'|'.join(sorted(_KINDS, key=len, reverse=True))})\b\.?\s*"
    rf"({_ITEM}(?:\s*(?:,|and|or|&|to)\s*{_ITEM})*)",
    re.IGNORECASE,
)
_ORDER = r"\b(?:order|o)\b\.?\s*(\d{1,2}|[IVXL]+)\b"
_ORDER_BEFORE = re.compile(rf"{_ORDER}[\s,]*$", re.IGNORECASE)
_ORDER_AFTER = re.compile(rf"[\s,]*(?:of\s+)?{_ORDER}", re.IGNORECASE)
_BARE = re.compile(rf"\s*({_ITEM})")
_BARE_AT_END = re.compile(rf"({_ITEM})\s*(?:of\s+(?:the\s+)?)?$")


class NamedAct(NamedTuple):
    act: ActSummary
    start: int
    end: int


class NamedUnit(NamedTuple):
    """A section named in a question. ``kind`` is None when only its number was given."""

    act_id: str
    kind: ProvisionKind | None
    number: str
    order: str | None = None
    """The Order that a rule is in, as printed: "XXXIX"."""


class References(NamedTuple):
    acts: tuple[ActSummary, ...]
    units: tuple[NamedUnit, ...]


class _Name(NamedTuple):
    words: frozenset[str]
    pattern: re.Pattern[str]


@cache
def _names(act: ActSummary) -> tuple[_Name, ...]:
    title = act.title.removeprefix("The ")
    without_year = re.sub(r",?\s*\d{4}$", "", title)
    names = {title, without_year, act.cite_as, *act.aliases}
    names |= {f"{name} {act.year}" for name in names}
    found = []
    for name in names:
        # "IT" is an Act and "it" is a word, so a very short name must match exactly.
        flags = re.IGNORECASE if len(name) > 2 else re.NOFLAG
        pattern = r"[\s,]+".join(re.escape(word) for word in re.split(r"[\s,]+", name))
        found.append(_Name(_words(name), re.compile(rf"(?<!\w){pattern}(?!\w)", flags)))
    return tuple(found)


def _words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", text.lower()))


def _named_acts(question: str, acts: Iterable[ActSummary]) -> list[NamedAct]:
    asked = _words(question)
    found = [
        NamedAct(act, *match.span())
        for act in acts
        for name in _names(act)
        # Comparing words first is quick, and rules out nearly all of the 800 or so Acts.
        if name.words <= asked
        for match in name.pattern.finditer(question)
    ]
    # The longest name wins: "Evidence Act, 1872" also contains "Evidence Act". When Acts share
    # a name, prefer the ones in force, unless the question gives the year.
    found.sort(key=lambda n: (n.start - n.end, n.act.status == ActStatus.REPEALED, -n.act.year))
    kept: list[NamedAct] = []
    for candidate in found:
        if all(candidate.end <= k.start or candidate.start >= k.end for k in kept):
            kept.append(candidate)
    return sorted(kept, key=lambda n: n.start)


def _roman(number: int) -> str:
    result = ""
    steps = ((50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))
    for value, letters in steps:
        count, number = divmod(number, value)
        result += letters * count
    return result


def _order_of(question: str, start: int, end: int) -> str | None:
    """The Order written around a rule: "Order 39 rule 1" or "rule 1 of Order XXXIX"."""
    found = _ORDER_BEFORE.search(question, 0, start) or _ORDER_AFTER.match(question, end)
    if found is None:
        return None
    return _roman(int(found[1])) if found[1].isdigit() else found[1].upper()


def _numbers(text: str) -> list[str]:
    return [n.replace("-", "").upper() for n in re.findall(rf"(?<!\()\b{_NUMBER}(?!\))", text)]


def _act_for(start: int, end: int, acts: list[NamedAct], question: str) -> NamedAct | None:
    """The Act right after a section ("s. 302 of the IPC"), or else the last one before it."""
    after = next((a for a in acts if a.start >= end), None)
    if after and re.fullmatch(
        r"[\s,]*(?:(?:of|in|under)\s+)?(?:the\s+)?", question[end : after.start]
    ):
        return after
    before = [a for a in acts if a.end <= start]
    return before[-1] if before else after


def find_references(question: str, acts: Iterable[ActSummary]) -> References:
    acts = list(acts)
    named = _named_acts(question, acts)
    # People write "Article 21" without saying that it is in the Constitution.
    constitution = next((a.id for a in acts if a.title.startswith("The Constitution of")), None)
    units: list[tuple[int, NamedUnit]] = []
    taken: list[tuple[int, int]] = [(a.start, a.end) for a in named]

    def free(start: int, end: int) -> bool:
        return all(end <= s or start >= e for s, e in taken)

    for match in _WITH_KIND.finditer(question):
        act = _act_for(match.start(), match.end(), named, question)
        kind = _KINDS[match[1].lower()]
        act_id = act.act.id if act else constitution if kind == ProvisionKind.ARTICLE else None
        if act_id is None or not free(*match.span()):
            continue
        taken.append(match.span())
        order = _order_of(question, *match.span()) if kind == ProvisionKind.RULE else None
        units += [(match.start(), NamedUnit(act_id, kind, n, order)) for n in _numbers(match[2])]
    for act in named:
        after = _BARE.match(question, act.end)
        before = _BARE_AT_END.search(question, 0, act.start)
        for bare in (after, before):
            if bare and free(*bare.span(1)):
                taken.append(bare.span(1))
                units += [
                    (bare.start(1), NamedUnit(act.act.id, None, n)) for n in _numbers(bare[1])
                ]
    units.sort(key=lambda u: u[0])
    return References(
        acts=tuple({a.act.id: a.act for a in named}.values()),
        units=tuple(dict.fromkeys(unit for _, unit in units)),
    )
