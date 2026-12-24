"""Finds a quote in the text of a provision, word for word."""

from typing import NamedTuple

SHORTEST_QUOTE = 8
_SAME = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}
)


class Span(NamedTuple):
    start: int
    end: int


def _plain(text: str) -> tuple[str, list[int]]:
    """The text with spaces, quote marks, dashes and capitals evened out.

    Also returns where each remaining character stood in the original.
    """
    characters: list[str] = []
    positions: list[int] = []
    for position, character in enumerate(text):
        if character.isspace():
            if not characters or characters[-1] == " ":
                continue
            character = " "
        lowered = character.translate(_SAME).lower()
        characters.append(lowered if len(lowered) == 1 else character)
        positions.append(position)
    return "".join(characters), positions


def find_quote(quote: str, text: str) -> Span | None:
    """Where the quote stands in the text, or None if it is not there as whole words.

    Differences in spacing, capitals and the style of quote marks are allowed, because models
    change those. The span always covers the Act's own characters.
    """
    wanted = _plain(quote.strip(" \t\n\"'\u201c\u201d\u2018\u2019\u2026."))[0].strip()
    if len(wanted) < SHORTEST_QUOTE:
        return None
    plain, positions = _plain(text)
    start = plain.find(wanted)
    while start != -1:
        end = start + len(wanted)
        starts_word = start == 0 or not (plain[start - 1].isalnum() and wanted[0].isalnum())
        ends_word = end == len(plain) or not (plain[end].isalnum() and wanted[-1].isalnum())
        if starts_word and ends_word:
            return Span(positions[start], positions[end - 1] + 1)
        start = plain.find(wanted, start + 1)
    return None
