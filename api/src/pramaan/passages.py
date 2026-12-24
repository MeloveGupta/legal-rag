"""Cuts sections into passages of similar length, for search."""

from collections.abc import Iterator
from textwrap import wrap

from pydantic import Field

from pramaan.law import UNITS, Act, Model, Provision, ProvisionId, citation_label

MAX_LENGTH = 1200


class Passage(Model):
    unit_id: ProvisionId
    position: int = Field(ge=0)
    label: str
    heading: str | None
    body: str


def _bodies(unit: Provision) -> list[str]:
    """Joins neighbouring clauses while they fit, so that a passage never splits a short one."""
    bodies: list[str] = []
    for provision in unit.walk():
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
