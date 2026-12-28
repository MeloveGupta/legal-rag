import json
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from pramaan.answering import SCHEMA, answer
from pramaan.app import Answerer, create_app
from pramaan.contract import AnswerStatus
from pramaan.ledger import Ledger, forget_answers
from pramaan.models import (
    FirstAvailable,
    ModelUnavailable,
    OpenAICompatible,
    OutOfQuota,
    Reply,
)
from pramaan.quotes import find_quote
from pramaan.store import Pool, PostgresStore, Store

ACT = "sample-libraries-2024"
LATE = "What happens if I return a book late?"
TOMORROW = datetime(2030, 1, 2, tzinfo=UTC)


class FakeModel:
    """Replies with prepared claims, each a text and its quotes, and keeps what it was asked."""

    def __init__(self, *claims: tuple[str, list[str]], error: Exception | None = None) -> None:
        self._claims = [
            {"text": text, "quotes": [{"line": "9.9", "quote": q} for q in quotes]}
            for text, quotes in claims
        ]
        self._error = error
        self.prompts: list[str] = []

    def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
        self.prompts.append(user)
        if self._error:
            raise self._error
        return Reply(text=json.dumps({"claims": self._claims}), model="fake")


GOOD = ("You pay a daily charge.", ["pay a charge of two rupees"])


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ("shall pay a charge", "shall pay a charge"),
        ("  Shall  pay\na charge. ", "shall pay a charge"),
        ("the \u201clate\u201d borrower's book", 'the "late" borrower\u2019s book'),
        ("hall pay a charge", None),
        ("shall not pay a charge", None),
        ("shall pay ... charge", None),
        ("a", None),
        ("", None),
    ],
)
def test_quotes_must_match_word_for_word(quote: str, found: str | None) -> None:
    text = 'Whoever keeps the "late" borrower\u2019s book shall pay a charge.'
    span = find_quote(quote, text)
    assert (text[span.start : span.end] if span else None) == found


def test_an_answer_cites_the_exact_clause(store: Store) -> None:
    result = answer(store, FakeModel(GOOD), LATE)
    assert result.status == AnswerStatus.ANSWERED
    citation = result.claims[0].citations[0]
    assert citation.provision.label == "SLLA s. 5(1)"
    provision = store.provision(citation.provision.id)
    assert provision is not None
    assert provision.text[citation.start : citation.end] == citation.quote
    assert f"{ACT}/s5" not in [related.id for related in result.related]
    assert [stage.name for stage in result.trace.stages] == ["search", "write", "check"]


def test_a_claim_with_any_invented_quote_is_dropped(store: Store) -> None:
    model = FakeModel(
        GOOD,
        ("You go to prison.", ["shall be imprisoned"]),
        ("You pay, or go to prison.", ["pay a charge of two rupees", "shall be imprisoned"]),
        ("Trust me.", []),
    )
    result = answer(store, model, LATE)
    assert [claim.text for claim in result.claims] == ["You pay a daily charge."]
    assert result.trace.claims_dropped == 3


def test_nothing_left_after_two_tries_is_a_refusal(store: Store) -> None:
    model = FakeModel(("Prison.", ["shall be imprisoned"]))
    result = answer(store, model, LATE)
    assert result.status == AnswerStatus.NOT_COVERED
    assert (len(model.prompts), result.trace.claims_dropped) == (2, 2)
    assert result.related


def test_a_miscopied_quote_gets_a_second_try(store: Store) -> None:
    class Careless(FakeModel):
        def complete(self, system: str, user: str, schema: dict[str, Any]) -> Reply:
            reply = super().complete(system, user, schema)
            slip = len(self.prompts) == 1
            return Reply(text=reply.text.replace("two", "2") if slip else reply.text, model="fake")

    model = Careless(GOOD)
    result = answer(store, model, LATE)
    assert result.status == AnswerStatus.ANSWERED
    assert "- pay a charge of 2 rupees" in model.prompts[1]
    assert [s.name for s in result.trace.stages] == ["search", "write", "check", "write again"]


@pytest.mark.parametrize("label", ["[1.1] (1) ", "(1) ", "(1)(a) ", "[1.1] "])
def test_a_line_label_copied_with_the_quote_is_ignored(store: Store, label: str) -> None:
    quote = "A borrower who returns a book after the loan period"
    result = answer(store, FakeModel(("You pay.", [label + quote])), LATE)
    assert result.claims[0].citations[0].quote == quote


def test_the_model_is_not_called_when_nothing_was_found(store: Store) -> None:
    model = FakeModel(GOOD)
    result = answer(store, model, "zzzz")
    assert (result.status, model.prompts) == (AnswerStatus.NOT_COVERED, [])


def test_the_model_is_told_when_an_act_is_repealed(store: Store) -> None:
    model = FakeModel()
    answer(store, model, "s. 9 Old Sample Libraries Act")
    assert (
        "1951 (this Act is repealed), SLA 1951 s. 9 (replaced by SLLA s. 5): Fines"
        in model.prompts[0]
    )
    assert "[2.1] (1) A borrower who returns a book after the loan period" in model.prompts[0]


def test_running_out_of_quota_still_lists_the_sections(store: Store) -> None:
    result = answer(store, FakeModel(error=OutOfQuota(TOMORROW)), LATE)
    assert (result.status, result.answers_return_at) == (AnswerStatus.LIMIT_REACHED, TOMORROW)
    assert result.related[0].id == f"{ACT}/s5"


def test_the_next_model_takes_over() -> None:
    def ask(*errors: Exception | None) -> Reply:
        return FirstAvailable([FakeModel(error=e) for e in errors]).complete("", "", {})

    assert ask(OutOfQuota(TOMORROW), None).model == "fake"
    with pytest.raises(OutOfQuota):
        ask(OutOfQuota(TOMORROW), OutOfQuota(TOMORROW))
    with pytest.raises(ModelUnavailable) as raised:
        ask(OutOfQuota(TOMORROW), ModelUnavailable("down"))
    assert not isinstance(raised.value, OutOfQuota)


def _provider(respond: httpx.Response, seen: list[httpx.Request]) -> OpenAICompatible:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return respond

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return OpenAICompatible(
        "https://example.com/v1", "key", "some-model", enforces_schema=True, client=client
    )


def test_a_provider_is_called_the_openai_way() -> None:
    seen: list[httpx.Request] = []
    body = {"choices": [{"message": {"content": "{}"}}]}
    reply = _provider(httpx.Response(200, json=body), seen).complete("rules", "question", SCHEMA)
    assert reply == Reply(text="{}", model="some-model")
    assert str(seen[0].url) == "https://example.com/v1/chat/completions"
    assert seen[0].headers["authorization"] == "Bearer key"
    assert json.loads(seen[0].content)["response_format"]["json_schema"]["schema"] == SCHEMA


def test_thinking_can_be_turned_off() -> None:
    seen: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    for thinks in (True, False):
        OpenAICompatible(
            "https://example.com", "key", "m", enforces_schema=False, thinks=thinks, client=client
        ).complete("rules", "question", SCHEMA)
    assert "chat_template_kwargs" not in seen[0]
    assert seen[1]["chat_template_kwargs"] == {"enable_thinking": False}


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(429, headers={"retry-after": "60"}), OutOfQuota),
        (httpx.Response(429), OutOfQuota),
        (httpx.Response(500), ModelUnavailable),
        (httpx.Response(200, text="not json"), ModelUnavailable),
        (httpx.Response(200, json={"choices": []}), ModelUnavailable),
        (httpx.Response(200, json={"choices": [{"message": {"content": None}}]}), ModelUnavailable),
    ],
)
def test_provider_failures(response: httpx.Response, error: type[Exception]) -> None:
    with pytest.raises(ModelUnavailable) as raised:
        _provider(response, []).complete("", "", {})
    assert type(raised.value) is error
    if isinstance(raised.value, OutOfQuota):
        assert raised.value.returns_at > datetime.now(UTC)


def _client(pool: Pool, database: PostgresStore, model: FakeModel, allowance: int) -> TestClient:
    with pool.connection() as conn:
        conn.execute("truncate answers, visits")
    ledger = Ledger(pool, "secret", "test", allowance)
    return TestClient(create_app(database, Answerer(database, model, ledger)))


def _ask(client: TestClient, question: str, address: str = "1.1.1.1") -> httpx.Response:
    headers = {"x-vercel-forwarded-for": address}
    return client.post("/api/v1/ask", json={"question": question}, headers=headers)


def test_a_repeated_question_is_free(pool: Pool, database: PostgresStore) -> None:
    model = FakeModel(GOOD)
    with _client(pool, database, model, allowance=1) as client:
        first = _ask(client, LATE).json()
        again = _ask(client, "what happens if I  return a book LATE").json()
        assert first["trace"]["from_cache"] is False
        assert again["trace"]["from_cache"] is True
        assert (again["claims"], len(model.prompts)) == (first["claims"], 1)
        forget_answers(pool)
        assert _ask(client, LATE, "2.2.2.2").json()["trace"]["from_cache"] is False


def test_each_visitor_has_a_daily_allowance(pool: Pool, database: PostgresStore) -> None:
    with _client(pool, database, FakeModel(GOOD), allowance=2) as client:
        statuses = [_ask(client, f"{LATE} {n}").status_code for n in range(3)]
        assert statuses == [200, 200, 429]
        assert _ask(client, "Is ink damage?", "2.2.2.2").status_code == 200
    with pool.connection() as conn:
        rows = conn.execute("select visitor from visits").fetchall()
    assert not any("1.1.1.1" in visitor for (visitor,) in rows)


def test_a_day_without_quota_is_not_remembered(pool: Pool, database: PostgresStore) -> None:
    with _client(pool, database, FakeModel(error=OutOfQuota(TOMORROW)), allowance=5) as client:
        assert _ask(client, LATE).json()["status"] == "limit_reached"
        assert _ask(client, LATE).json()["trace"]["from_cache"] is False


def test_a_failing_model_gives_a_plain_message(pool: Pool, database: PostgresStore) -> None:
    model = FakeModel(error=ModelUnavailable("secret detail"))
    with _client(pool, database, model, allowance=5) as client:
        response = _ask(client, LATE)
    assert response.status_code == 503
    assert "secret detail" not in response.text
