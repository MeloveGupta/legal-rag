"""What the API returns. The site's TypeScript types are generated from these models."""

from datetime import datetime
from enum import StrEnum
from typing import Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from pramaan.law import (
    ActId,
    ActStatus,
    Mapping,
    Model,
    ProvisionId,
    ProvisionKind,
    ProvisionStatus,
    Source,
)

MAX_QUESTION_LENGTH = 1000


class DataSource(StrEnum):
    SAMPLE = "sample"
    DATABASE = "database"


class Health(Model):
    status: Literal["ok"] = "ok"
    data: DataSource


class Stats(Model):
    data: DataSource
    acts: int
    units: int = Field(description="Sections, articles, rules and other units cited by number.")


class ActSummary(Model):
    id: ActId
    title: str
    cite_as: str
    aliases: tuple[str, ...] = Field(description='Other names people use, such as "Evidence Act".')
    year: int
    status: ActStatus
    units: int
    is_sample: bool


class OutlineItem(Model):
    """A container or a unit in an Act's table of contents."""

    id: ProvisionId
    kind: ProvisionKind
    number: str | None
    heading: str | None
    opening: str | None = Field(description="The first words, for a unit that has no heading.")
    status: ProvisionStatus
    children: tuple["OutlineItem", ...] = ()


class ActOutline(Model):
    act: ActSummary
    act_number: str | None
    source: Source
    contents: tuple[OutlineItem, ...]


class ProvisionRef(Model):
    id: ProvisionId
    label: str = Field(description='"BNS s. 103(1)".')
    heading: str | None


class ProvisionNode(Model):
    id: ProvisionId
    kind: ProvisionKind
    number: str | None
    heading: str | None
    label: str
    text: str
    pdf_page: int
    status: ProvisionStatus
    amendment_notes: tuple[str, ...]
    missing_change: str | None = Field(
        None, description="A later change to this provision, or around it, that the text lacks."
    )
    children: tuple["ProvisionNode", ...] = ()


class ProvisionPage(Model):
    act: ActSummary
    source: Source
    breadcrumbs: tuple[ProvisionRef, ...]
    provision: ProvisionNode
    previous: ProvisionRef | None
    next: ProvisionRef | None


class MappingResult(Model):
    mapping: Mapping
    old: ProvisionRef | None
    new: ProvisionRef | None


class SearchHit(Model):
    provision: ProvisionRef
    act_title: str
    snippet: str


class SearchResults(Model):
    query: str
    hits: tuple[SearchHit, ...]


class Question(Model):
    question: str = Field(min_length=3, max_length=MAX_QUESTION_LENGTH)


class Citation(Model):
    """A quote that code has found, word for word, in the cited provision's own text."""

    provision: ProvisionRef
    act_title: str
    quote: str = Field(min_length=1)
    start: int = Field(ge=0, description="Where the quote starts in the provision's text.")
    end: int = Field(description="Where the quote ends, exclusive.")
    pdf_page: int = Field(ge=1)
    source_url: str
    missing_change: str | None = Field(
        None, description="Warn with this: a later change that the quoted text does not have."
    )

    @model_validator(mode="after")
    def offsets_match_quote(self) -> Self:
        if self.end - self.start != len(self.quote):
            raise ValueError("start and end do not span the quote")
        return self


class Claim(Model):
    text: str = Field(min_length=1)
    citations: tuple[Citation, ...] = Field(min_length=1)


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    NOT_COVERED = "not_covered"
    LIMIT_REACHED = "limit_reached"


FoundBy = Literal["direct", "mapping", "keyword", "vector", "cross_reference"]


class Candidate(Model):
    """A provision that search considered."""

    provision: ProvisionRef
    found_by: tuple[FoundBy, ...]
    score: float
    used: bool


class Stage(Model):
    name: str
    milliseconds: int = Field(ge=0)


class Trace(Model):
    """Shown on the "How this was answered" page."""

    understood_as: tuple[str, ...] = Field(description="The parts the question was split into.")
    recognised: tuple[ProvisionRef, ...] = Field(description="Provisions named in the question.")
    candidates: tuple[Candidate, ...]
    stages: tuple[Stage, ...]
    model: str | None = Field(description="None when no LLM was called.")
    claims_dropped: int = Field(ge=0, description="Claims removed because a quote was not found.")
    from_cache: bool = False


class Answer(Model):
    id: UUID
    question: str
    status: AnswerStatus
    claims: tuple[Claim, ...]
    related: tuple[ProvisionRef, ...] = Field(description="Closest sections, also on a refusal.")
    answers_return_at: datetime | None = Field(
        None, description="Set when the day's AI answers have run out."
    )
    trace: Trace
    is_sample: bool = False

    @model_validator(mode="after")
    def status_matches_content(self) -> Self:
        if (self.status == AnswerStatus.ANSWERED) != bool(self.claims):
            raise ValueError("only an answered question has claims, and it must have some")
        if (self.status == AnswerStatus.LIMIT_REACHED) != (self.answers_return_at is not None):
            raise ValueError("answers_return_at is set only when the limit is reached")
        return self


class Problem(Model):
    detail: str
