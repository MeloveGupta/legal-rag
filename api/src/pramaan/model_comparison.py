"""Compares language models on the same questions, to choose the one that writes the answers."""

import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from itertools import chain, zip_longest
from pathlib import Path
from statistics import median

from pramaan.answering import VERSION, answer
from pramaan.contract import Answer, AnswerStatus
from pramaan.evaluation import is_inside
from pramaan.law import Model, ProvisionId
from pramaan.models import ChatModel, ModelUnavailable
from pramaan.questions import EvalQuestion, Split
from pramaan.search import MeaningSearch
from pramaan.store import Store

LONGEST_WAIT_SECONDS = 120
ATTEMPTS = 3


class SavedAnswer(Model):
    """One line of the answers file, which people also read to grade the answers."""

    model: str
    version: str
    question: EvalQuestion
    answer: Answer


def pick_questions(questions: Iterable[EvalQuestion], size: int) -> list[EvalQuestion]:
    """The same number of each kind, in a fixed mixed order. Never from the held-out half."""
    by_kind: dict[str, list[EvalQuestion]] = defaultdict(list)
    for question in sorted(questions, key=lambda q: sha256(q.id.encode()).hexdigest()):
        if question.split == Split.TUNING:
            by_kind[question.kind].append(question)
    turns = zip_longest(*(by_kind[kind] for kind in sorted(by_kind)))
    return [question for question in chain.from_iterable(turns) if question][:size]


def _ask(
    store: Store,
    model: ChatModel,
    question: str,
    by_meaning: MeaningSearch | None,
    sleep: Callable[[float], None],
) -> Answer | None:
    """Waits out a limit per minute. None when the day's allowance is used up."""
    for _ in range(ATTEMPTS):
        result = answer(store, model, question, by_meaning)
        if result.answers_return_at is None:
            return result
        wait = (result.answers_return_at - datetime.now(UTC)).total_seconds()
        if wait > LONGEST_WAIT_SECONDS:
            return None
        sleep(max(wait, 0) + 1)
    return None


def collect_answers(
    store: Store,
    models: Mapping[str, ChatModel],
    questions: Sequence[EvalQuestion],
    saved: Path,
    by_meaning: MeaningSearch | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, dict[str, Answer | None]]:
    """Every model's answers by question id. None marks a reply that could not be used.

    Answers are saved as they come, so that a run on the next day carries on from there."""
    answers: dict[str, dict[str, Answer | None]] = {name: {} for name in models}
    wanted = {question.id: question for question in questions}
    if saved.exists():
        for line in saved.read_text("utf-8").splitlines():
            old = SavedAnswer.model_validate_json(line)
            if (
                old.model in answers
                and old.version == VERSION
                and wanted.get(old.question.id) == old.question
            ):
                answers[old.model][old.question.id] = old.answer

    saved.parent.mkdir(parents=True, exist_ok=True)
    with saved.open("a", encoding="utf-8") as file:
        for name, model in models.items():
            for question in questions:
                if question.id in answers[name]:
                    continue
                try:
                    result = _ask(store, model, question.question, by_meaning, sleep)
                except ModelUnavailable as error:
                    print(f"{name}, {question.id}: {error}")
                    answers[name][question.id] = None
                    continue
                if result is None:
                    print(f"{name}: out of quota after {len(answers[name])} questions.")
                    break
                answers[name][question.id] = result
                entry = SavedAnswer(model=name, version=VERSION, question=question, answer=result)
                file.write(entry.model_dump_json() + "\n")
                file.flush()
    return answers


def _covers(question: EvalQuestion, unit_ids: Iterable[ProvisionId]) -> bool:
    """Whether every group of needed provisions is there, itself or as part of a section."""
    found = list(unit_ids)
    return all(
        any(is_inside(needed, unit_id) for needed in group for unit_id in found)
        for group in question.needs
    )


def _cites_all(question: EvalQuestion, result: Answer) -> bool:
    """Counts a citation of the provision itself, of a part of it, or of what it is part of."""
    cited = {c.provision.id for claim in result.claims for c in claim.citations}
    return all(
        any(is_inside(needed, id_) or is_inside(id_, needed) for needed in group for id_ in cited)
        for group in question.needs
    )


def _share(outcomes: Sequence[bool]) -> str:
    return f"{sum(outcomes)} of {len(outcomes)}"


def _is_right(question: EvalQuestion, result: Answer) -> bool:
    if question.should_refuse:
        return result.status == AnswerStatus.NOT_COVERED
    return _cites_all(question, result)


def _was_shown(question: EvalQuestion, result: Answer) -> bool:
    return _covers(question, (c.provision.id for c in result.trace.candidates if c.used))


def _miss(question: EvalQuestion, result: Answer) -> str:
    """One line that shows a person what went wrong."""
    if question.should_refuse:
        wanted = f"should refuse: {question.reference_answer}"
    else:
        wanted = "needs " + ", ".join(group[0] for group in question.needs)
        wanted += "" if _was_shown(question, result) else " (search did not find all of it)"
    said = " ".join(
        f"{claim.text} [{', '.join(c.provision.label for c in claim.citations)}]"
        for claim in result.claims
    )
    return f"- {question.id}, {question.question} **Wanted:** {wanted} **Got:** {said or 'refused'}"


def _row(name: str, pairs: Sequence[tuple[EvalQuestion, Answer | None]]) -> str:
    refusals = [r for q, r in pairs if q.should_refuse and r]
    # Search is measured elsewhere, so a model is judged only where it was shown what it needed.
    shown = [(q, r) for q, r in pairs if not q.should_refuse and r and _was_shown(q, r)]
    results = [r for _, r in pairs if r]
    kept = sum(len(r.claims) for r in results)
    dropped = sum(r.trace.claims_dropped for r in results)
    seconds = [
        sum(s.milliseconds for s in r.trace.stages if s.name.startswith("write")) / 1000
        for r in results
        if r.trace.model
    ]
    cells = [
        name,
        _share([r.status == AnswerStatus.NOT_COVERED for r in refusals]),
        _share([r.status == AnswerStatus.ANSWERED for _, r in shown]),
        _share([_cites_all(q, r) for q, r in shown]),
        f"{dropped} of {kept + dropped}",
        str(len(pairs) - len(results)),
        f"{median(seconds):.1f} s" if seconds else "",
    ]
    return "| " + " | ".join(cells) + " |"


def report(
    questions: Sequence[EvalQuestion], answers: Mapping[str, Mapping[str, Answer | None]]
) -> str:
    """A Markdown table over the questions that every model got to, so that it is fair."""
    shared = [q for q in questions if all(q.id in given for given in answers.values())]
    progress = ", ".join(f"{name} {len(given)}" for name, given in answers.items())
    lines = [
        f"Compared on {len(shared)} tuning questions. Asked so far, of {len(questions)}: "
        f"{progress}.",
        "",
        "Answered and cited count only questions whose sections were among those the model read.",
        "",
        "| Model | Refused rightly | Answered | Cited all needed | Claims dropped | Unusable "
        "| Median time |",
        "| --- |" + " --- |" * 6,
        *(_row(name, [(q, given[q.id]) for q in shared]) for name, given in answers.items()),
    ]
    for name, given in answers.items():
        lines += ["", f"### Misses of {name}", ""]
        lines += [_miss(q, r) for q in shared if (r := given[q.id]) and not _is_right(q, r)]
    return "\n".join(lines) + "\n"
