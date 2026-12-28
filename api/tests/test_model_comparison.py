import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from pramaan.model_comparison import collect_answers, pick_questions, report
from pramaan.models import ModelUnavailable, OutOfQuota, Reply
from pramaan.questions import EvalQuestion
from pramaan.store import Store

ACT = "sample-libraries-2024"


def _question(number: int, text: str, *needs: str, split: str = "tuning") -> EvalQuestion:
    return EvalQuestion.model_validate(
        {
            "id": f"q{number:04}",
            "question": text,
            "kind": "lookup" if needs else "near_miss",
            "split": split,
            "needs": [[need] for need in needs],
            "reference_answer": "x",
        }
    )


LATE = _question(1, "What happens if I return a book late?", f"{ACT}/s5/1")
THEFT = _question(2, "Is stealing a book late at night a crime?")
SECRET = _question(3, "A secret question", split="held_out")


class Scripted:
    """Gives the prepared replies in order. An exception is raised instead."""

    def __init__(self, *replies: str | Exception) -> None:
        self._replies = list(replies)

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        quotes = [{"line": "1.1", "quote": reply}]
        claims = [{"text": "x", "quotes": quotes}] if reply else []
        return Reply(text=json.dumps({"claims": claims}), model="scripted")


GOOD = "pay a charge of two rupees"


def _out_of_quota(**wait: float) -> OutOfQuota:
    return OutOfQuota(datetime.now(UTC) + timedelta(**wait))


def test_kinds_take_turns_and_the_held_out_half_is_left_alone() -> None:
    more = [_question(n, "?", f"{ACT}/s1") for n in range(4, 9)]
    picked = pick_questions([LATE, THEFT, SECRET, *more], 2)
    assert {q.kind for q in picked} == {"lookup", "near_miss"}
    assert SECRET not in pick_questions([LATE, THEFT, SECRET], 10)


def test_the_report_scores_each_model(store: Store, tmp_path: Path) -> None:
    models = {
        "good": Scripted(GOOD, ""),
        "careless": Scripted("words that are not there", "nor are these", GOOD),
        "broken": Scripted(ModelUnavailable("down"), ""),
    }
    answers = collect_answers(store, models, [LATE, THEFT], tmp_path / "answers.jsonl")
    rows = {
        cells[1]: cells[2:7]
        for line in report([LATE, THEFT], answers).splitlines()
        if (cells := [cell.strip() for cell in line.split("|")]) and len(cells) > 7
    }
    assert rows["good"] == ["1 of 1", "1 of 1", "1 of 1", "0 of 1", "0"]
    assert rows["careless"] == ["0 of 1", "0 of 1", "0 of 1", "2 of 3", "0"]
    assert rows["broken"] == ["1 of 1", "0 of 0", "0 of 0", "0 of 0", "1"]


def test_the_report_shows_what_went_wrong(store: Store, tmp_path: Path) -> None:
    models = {"eager": Scripted("", GOOD)}
    answers = collect_answers(store, models, [LATE, THEFT], tmp_path / "answers.jsonl")
    late, theft = report([LATE, THEFT], answers).splitlines()[-2:]
    assert f"needs {ACT}/s5/1 **Got:** refused" in late
    assert "should refuse: x **Got:** x [SLLA s. 5(1)]" in theft


def test_a_later_run_carries_on(store: Store, tmp_path: Path) -> None:
    saved = tmp_path / "answers.jsonl"
    first = {"a": Scripted(GOOD, _out_of_quota(hours=5)), "b": Scripted(GOOD, "")}
    answers = collect_answers(store, first, [LATE, THEFT], saved)
    assert set(answers["a"]) == {LATE.id}
    assert report([LATE, THEFT], answers).startswith("Compared on 1 tuning questions.")

    second = {"a": Scripted(""), "b": Scripted()}
    answers = collect_answers(store, second, [LATE, THEFT], saved)
    assert set(answers["a"]) == set(answers["b"]) == {LATE.id, THEFT.id}


@pytest.mark.parametrize(("limits", "answered"), [(1, True), (3, False)])
def test_a_limit_per_minute_is_waited_out(
    store: Store, tmp_path: Path, limits: int, answered: bool
) -> None:
    waits: list[float] = []
    replies = [*(_out_of_quota(seconds=30) for _ in range(limits)), GOOD]
    answers = collect_answers(
        store, {"a": Scripted(*replies)}, [LATE], tmp_path / "a.jsonl", None, waits.append
    )
    assert (LATE.id in answers["a"]) == answered
    assert waits and all(25 < wait < 32 for wait in waits)
