"""Checks the evaluation questions against each other and against the Acts they cite."""

from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from pramaan.law import UNITS, Act
from pramaan.questions import EvalQuestion, Split


def read_questions(file: Path) -> list[EvalQuestion]:
    """Reads one question per line."""
    return [EvalQuestion.model_validate_json(line) for line in file.open(encoding="utf-8")]


def find_question_problems(questions: list[EvalQuestion], acts: Iterable[Act] = ()) -> list[str]:
    """Returns one plain sentence per problem.

    Without ``acts``, only the questions themselves are checked. With them, every provision a
    question needs must exist and have text, and no section may serve both halves.
    """
    problems = [
        f"{value} is used {count} times."
        for field in ("id", "question")
        for value, count in Counter(
            " ".join(getattr(q, field).lower().split()) for q in questions
        ).items()
        if count > 1
    ]
    has_text: dict[str, bool] = {}
    unit_of: dict[str, str] = {}
    for act in acts:
        for provision in act.walk():
            has_text[provision.id] = any(p.text.strip() for p in provision.walk())
            if provision.kind in UNITS:
                unit_of.update((p.id, provision.id) for p in provision.walk())
    if not has_text:
        return problems

    halves: dict[str, set[Split]] = {}
    for question in questions:
        for provision_id in (p for group in question.needs for p in group):
            if provision_id not in has_text:
                problems.append(f"{question.id} needs {provision_id}, which does not exist.")
            elif not has_text[provision_id]:
                problems.append(f"{question.id} needs {provision_id}, which has no text.")
            unit = unit_of.get(provision_id, provision_id)
            halves.setdefault(unit, set()).add(question.split)
    problems += [
        f"{unit} is needed by questions in both halves."
        for unit, splits in halves.items()
        if len(splits) > 1
    ]
    return problems
