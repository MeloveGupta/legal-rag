"""Prepared answers about the invented sample Act, so the site can be built before the pipeline."""

from importlib import resources

from pydantic import TypeAdapter

from pramaan.contract import Answer, AnswerStatus

_ANSWERS = TypeAdapter(list[Answer]).validate_json(
    (resources.files("pramaan") / "sample" / "answers.json").read_text("utf-8")
)


def sample_answers() -> list[Answer]:
    return _ANSWERS


def _normalise(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?. ")


def answer_from_samples(question: str) -> Answer:
    """The prepared answer to this question, or else the prepared refusal."""
    for answer in _ANSWERS:
        if _normalise(answer.question) == _normalise(question):
            return answer
    refusal = next(a for a in _ANSWERS if a.status == AnswerStatus.NOT_COVERED)
    return refusal.model_copy(update={"question": question})
