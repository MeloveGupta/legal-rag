"""The format of the evaluation questions."""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from pramaan.law import Model, ProvisionId


class QuestionKind(StrEnum):
    LOOKUP = "lookup"
    PLAIN_LANGUAGE = "plain_language"
    SEVERAL_SECTIONS = "several_sections"
    OLD_SECTION = "old_section"
    NEAR_MISS = "near_miss"
    OUT_OF_SCOPE = "out_of_scope"


class Split(StrEnum):
    TUNING = "tuning"
    HELD_OUT = "held_out"


REFUSALS = frozenset({QuestionKind.NEAR_MISS, QuestionKind.OUT_OF_SCOPE})


class EvalQuestion(Model):
    id: str = Field(pattern=r"^q\d{4}$")
    question: str
    kind: QuestionKind
    split: Split
    needs: tuple[tuple[ProvisionId, ...], ...] = Field(
        description="Every group is needed. Any one provision in a group satisfies it."
    )
    reference_answer: str = Field(description="For a refusal, why it cannot be answered.")

    @property
    def should_refuse(self) -> bool:
        return self.kind in REFUSALS

    @model_validator(mode="after")
    def needs_fit_kind(self) -> Self:
        if self.should_refuse == bool(self.needs) or not all(self.needs):
            raise ValueError("refusals need no provisions, and every other question needs some")
        return self
