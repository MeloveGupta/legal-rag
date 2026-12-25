"""Cuts sections into passages of similar length, for search."""

from collections.abc import Iterator
from textwrap import wrap

from pydantic import Field

from pramaan.law import (
    UNITS,
    Act,
    Model,
    Provision,
    ProvisionId,
    ProvisionKind,
    citation_label,
)

MAX_LENGTH = 1200
ROW_BREAK = " || "


class Passage(Model):
    unit_id: ProvisionId
    position: int = Field(ge=0)
    label: str
    heading: str | None
    body: str


def _table_bodies(text: str) -> Iterator[str]:
    """Cuts between rows, one row to a line, and repeats the header so that cells keep their
    meaning. A row that is too long by itself is cut inside."""
    header, *rows = text.split(ROW_BREAK)
    room = max(MAX_LENGTH - len(header) - 1, MAX_LENGTH // 2)
    lines: list[str] = []
    for row in rows:
        for piece in wrap(row, room, break_long_words=False):
            if lines and sum(len(line) + 1 for line in lines) + len(piece) > room:
                yield "\n".join([header, *lines])
                lines = []
            lines.append(piece)
    yield "\n".join([header, *lines])


def _bodies(unit: Provision) -> list[str]:
    """Joins neighbouring clauses while they fit, so that a passage never splits a short one."""
    bodies: list[str] = []
    for provision in unit.walk():
        if provision.kind == ProvisionKind.TABLE and ROW_BREAK in provision.text:
            bodies += _table_bodies(provision.text)
            continue
        for piece in wrap(provision.text, MAX_LENGTH, break_long_words=False):
            if bodies and len(bodies[-1]) + len(piece) < MAX_LENGTH:
                bodies[-1] += f"\n{piece}"
            else:
                bodies.append(piece)
    # A section without text, such as an omitted one, can still be looked up by number.
    return bodies or [""]


def passages(act: Act) -> Iterator[Passage]:
    def visit(provision: Provision, above: tuple[Provision, ...]) -> Iterator[Passage]:
        path = (*above, provision)
        if provision.kind not in UNITS:
            for child in provision.children:
                yield from visit(child, path)
            return
        label = citation_label(act.cite_as, path)
        for position, body in enumerate(_bodies(provision)):
            yield Passage(
                unit_id=provision.id,
                position=position,
                label=label,
                heading=provision.heading,
                body=body,
            )

    for top_level in act.provisions:
        yield from visit(top_level, ())
