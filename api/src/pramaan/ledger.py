"""Remembers answers, and how many new ones each visitor has had today."""

import hashlib
import hmac
from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from pramaan.contract import Answer
from pramaan.store import Pool


def _normalise(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?.! ")


class Ledger:
    def __init__(self, pool: Pool, secret: str, version: str, questions_per_visitor: int) -> None:
        self._pool = pool
        self._secret = secret.encode()
        self._version = version
        self._allowance = questions_per_visitor

    def recall(self, question: str) -> Answer | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "select answer from answers where question = %s and version = %s",
                (_normalise(question), self._version),
            ).fetchone()
        if row is None:
            return None
        answer = Answer.model_validate(row[0])
        trace = answer.trace.model_copy(update={"from_cache": True})
        return answer.model_copy(update={"trace": trace})

    def remember(self, answer: Answer) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                "insert into answers (question, version, answer) values (%s, %s, %s) "
                "on conflict (question, version) do nothing",
                (
                    _normalise(answer.question),
                    self._version,
                    Jsonb(answer.model_dump(mode="json")),
                ),
            )

    def admit(self, address: str) -> bool:
        """Counts a new question from this address. False when the day's allowance is used up."""
        day = datetime.now(UTC).date()
        visitor = hmac.new(self._secret, f"{day}|{address}".encode(), hashlib.sha256).hexdigest()
        with self._pool.connection() as conn:
            conn.execute("delete from visits where day < %s", (day,))
            row = conn.execute(
                "insert into visits (day, visitor, questions) values (%s, %s, 1) "
                "on conflict (day, visitor) do update set questions = visits.questions + 1 "
                "where visits.questions < %s returning questions",
                (day, visitor, self._allowance),
            ).fetchone()
        return row is not None


def forget_answers(pool: Pool) -> None:
    """Run it when the law changes, because old answers may no longer hold."""
    with pool.connection() as conn:
        conn.execute("delete from answers")
