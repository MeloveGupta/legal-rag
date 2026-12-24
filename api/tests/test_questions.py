from pathlib import Path

from pramaan.question_checks import find_question_problems, read_questions
from pramaan.questions import EvalQuestion, QuestionKind, Split
from pramaan.store import MemoryStore

QUESTIONS = Path(__file__).parent.parent / "evaluation" / "questions.jsonl"
LIBRARY = "sample-libraries-2024"


def question(number: int, needs: str, split: Split = Split.TUNING) -> EvalQuestion:
    return EvalQuestion(
        id=f"q{number:04}",
        question=f"Question {number}?",
        kind=QuestionKind.LOOKUP,
        split=split,
        needs=((needs,),),
        reference_answer="An answer.",
    )


def test_the_real_questions_are_consistent() -> None:
    questions = read_questions(QUESTIONS)
    assert find_question_problems(questions) == []
    assert sum(q.should_refuse for q in questions) >= 80


def test_each_kind_is_split_evenly() -> None:
    questions = read_questions(QUESTIONS)
    for kind in QuestionKind:
        splits = [q.split for q in questions if q.kind == kind]
        assert abs(splits.count(Split.TUNING) - splits.count(Split.HELD_OUT)) <= 1


def test_repeated_questions_are_reported() -> None:
    first = question(1, f"{LIBRARY}/s3")
    second = first.model_copy(update={"id": "q0002", "question": "question  1?"})
    assert find_question_problems([first, second]) == ["question 1? is used 2 times."]


def test_a_missing_provision_is_reported(sample: MemoryStore) -> None:
    problems = find_question_problems([question(1, f"{LIBRARY}/s99")], sample._acts.values())
    assert problems == [f"q0001 needs {LIBRARY}/s99, which does not exist."]


def test_a_section_used_in_both_halves_is_reported(sample: MemoryStore) -> None:
    both = [question(1, f"{LIBRARY}/s2/a"), question(2, f"{LIBRARY}/s2/b", Split.HELD_OUT)]
    problems = find_question_problems(both, sample._acts.values())
    assert problems == [f"{LIBRARY}/s2 is needed by questions in both halves."]
