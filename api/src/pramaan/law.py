"""How Pramaan stores the law.

An Act is a tree of provisions. Each provision keeps only its own words, and its children
keep theirs, so a citation can point at one exact clause.
"""

from collections.abc import Iterator
from datetime import date
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

ActId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*-\d{4}$")]
ProvisionId = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*-\d{4}(/[a-z0-9]+(-[a-z0-9]+)*)+$")
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ProvisionKind(StrEnum):
    # Containers: they group provisions and are not cited on their own.
    PART = "part"
    CHAPTER = "chapter"
    HEADING = "heading"
    SCHEDULE = "schedule"
    ORDER = "order"
    # Top-level citable units.
    PREAMBLE = "preamble"
    SECTION = "section"
    ARTICLE = "article"
    RULE = "rule"
    ENTRY = "entry"
    # Pieces of a citable unit.
    SUBSECTION = "subsection"
    CLAUSE = "clause"
    SUBCLAUSE = "subclause"
    PARAGRAPH = "paragraph"
    PROVISO = "proviso"
    EXPLANATION = "explanation"
    EXCEPTION = "exception"
    ILLUSTRATION = "illustration"
    TABLE = "table"


CONTAINERS = frozenset(
    {
        ProvisionKind.PART,
        ProvisionKind.CHAPTER,
        ProvisionKind.HEADING,
        ProvisionKind.SCHEDULE,
        ProvisionKind.ORDER,
    }
)
UNITS = frozenset(
    {
        ProvisionKind.PREAMBLE,
        ProvisionKind.SECTION,
        ProvisionKind.ARTICLE,
        ProvisionKind.RULE,
        ProvisionKind.ENTRY,
    }
)


class ProvisionStatus(StrEnum):
    IN_FORCE = "in_force"
    NOT_YET_IN_FORCE = "not_yet_in_force"
    OMITTED = "omitted"
    REPEALED = "repealed"


class Provision(Model):
    id: ProvisionId
    kind: ProvisionKind
    number: str | None = Field(None, description='As printed, without brackets: "103", "1", "a".')
    heading: str | None = None
    text: str = Field("", description="This provision's own words, without its children's.")
    pdf_page: int = Field(ge=1, description="Page in the source PDF, counted as a viewer does.")
    status: ProvisionStatus = ProvisionStatus.IN_FORCE
    amendment_notes: tuple[str, ...] = Field(
        (), description="Footnotes about amendments. Never mixed into the text."
    )
    missing_change: str | None = Field(
        None, description="A later change that the text does not have, so readers can be warned."
    )
    children: tuple["Provision", ...] = ()

    def walk(self) -> Iterator["Provision"]:
        yield self
        for child in self.children:
            yield from child.walk()


class ActStatus(StrEnum):
    IN_FORCE = "in_force"
    PARTLY_IN_FORCE = "partly_in_force"
    NOT_YET_IN_FORCE = "not_yet_in_force"
    REPEALED = "repealed"


class Source(Model):
    url: HttpUrl
    publisher: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    retrieved_on: date


class ContentsEntry(Model):
    """One line of the Act's own printed contents list, used to check the parse."""

    number: str
    heading: str


class Act(Model):
    id: ActId
    title: str = Field(description='Short title with year: "The Bharatiya Nyaya Sanhita, 2023".')
    cite_as: str = Field(description='Name used in citations: "BNS".')
    aliases: tuple[str, ...] = Field((), description="Other names people use for this Act.")
    act_number: str | None = Field(None, description='"45 of 2023".')
    year: int = Field(ge=1800, le=2100)
    status: ActStatus
    in_force_from: date | None = None
    repealed_on: date | None = None
    source: Source
    printed_contents: tuple[ContentsEntry, ...] = ()
    provisions: tuple[Provision, ...] = Field(min_length=1)
    is_sample: bool = Field(False, description="True for invented text used in development.")

    @model_validator(mode="after")
    def ids_are_consistent(self) -> Self:
        seen: set[str] = set()
        for provision in self.walk():
            if not provision.id.startswith(f"{self.id}/"):
                raise ValueError(f"{provision.id} does not belong to {self.id}")
            if provision.id in seen:
                raise ValueError(f"{provision.id} appears twice")
            seen.add(provision.id)
            if provision.kind not in CONTAINERS:
                for child in provision.children:
                    if not child.id.startswith(f"{provision.id}/"):
                        raise ValueError(f"{child.id} is not under {provision.id}")
        return self

    def walk(self) -> Iterator[Provision]:
        for provision in self.provisions:
            yield from provision.walk()


class MappingRelation(StrEnum):
    SAME = "same"
    CHANGED = "changed"
    DROPPED = "dropped"
    NEW = "new"


class Mapping(Model):
    """Links a provision of a repealed Act to its successor. Splits and merges use several rows."""

    old_id: ProvisionId | None
    new_id: ProvisionId | None
    relation: MappingRelation
    note: str = Field("", description="What changed, in plain words.")
    source_url: HttpUrl

    @model_validator(mode="after")
    def sides_match_relation(self) -> Self:
        expected = {
            MappingRelation.DROPPED: (True, False),
            MappingRelation.NEW: (False, True),
        }.get(self.relation, (True, True))
        if (self.old_id is not None, self.new_id is not None) != expected:
            raise ValueError(f"old_id and new_id do not fit relation '{self.relation}'")
        return self


_PREFIX = {
    ProvisionKind.SECTION: "s. ",
    ProvisionKind.ARTICLE: "art. ",
    ProvisionKind.RULE: "r. ",
    ProvisionKind.ENTRY: "entry ",
    ProvisionKind.ORDER: "Order ",
    ProvisionKind.SCHEDULE: "Schedule ",
    ProvisionKind.CHAPTER: "Chapter ",
    ProvisionKind.PART: "Part ",
}
_BRACKETED = {
    ProvisionKind.SUBSECTION,
    ProvisionKind.CLAUSE,
    ProvisionKind.SUBCLAUSE,
    ProvisionKind.PARAGRAPH,
}


def citation_label(cite_as: str, path: tuple[Provision, ...]) -> str:
    """The way a lawyer would write it: "BNS s. 103(1), proviso".

    ``path`` runs from the top of the Act down to the cited provision. Chapters and parts are
    left out, because section numbers are unique without them. Inside a schedule they are not, so
    a part of a schedule is kept.
    """
    skipped = {ProvisionKind.PART, ProvisionKind.CHAPTER, ProvisionKind.HEADING}
    in_schedule = path[0].kind == ProvisionKind.SCHEDULE
    parts = [
        p for p in path if p.kind not in skipped or (in_schedule and p.kind == ProvisionKind.PART)
    ] or [path[-1]]
    label = cite_as
    for index, part in enumerate(parts):
        separator = " " if index == 0 else ", "
        if part.kind == ProvisionKind.PART and (part.heading or "").startswith("List "):
            # The Constitution's Seventh Schedule has three lists, each numbered from 1.
            label += f"{separator}List {part.number or ''}".rstrip()
        elif part.kind in _BRACKETED and part.number:
            label += f"({part.number})"
        elif part.kind in _PREFIX:
            label += f"{separator}{_PREFIX[part.kind]}{part.number or ''}".rstrip()
        else:
            label += f"{separator}{part.kind.value} {part.number or ''}".rstrip()
    return label
