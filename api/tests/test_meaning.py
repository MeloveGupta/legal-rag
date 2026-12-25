import json
from collections.abc import Iterator

import httpx
import pytest

from pramaan.embeddings import Cloudflare
from pramaan.law import Act
from pramaan.meaning import SearchByMeaning, make_vectors
from pramaan.search import search
from pramaan.store import MemoryStore, Pool, PostgresStore, save_act, save_changed

ACT = "sample-libraries-2024"
IDEAS = {"tardy": 1, "late": 1, "delay": 1, "appeal": 2, "complain": 2, "ink": 3, "damage": 3}


class Provider:
    """Gives texts with the same idea the same direction. ``allowance`` counts requests."""

    def __init__(self, allowance: int = 1000) -> None:
        self.allowance = allowance
        self.texts = 0
        self.client = Cloudflare(
            "a", "t", httpx.Client(transport=httpx.MockTransport(self._handle)), attempts=1
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        if self.allowance == 0:
            return httpx.Response(429, text="daily allowance used up")
        self.allowance -= 1
        texts = json.loads(request.content)["text"]
        self.texts += len(texts)
        return httpx.Response(200, json={"result": {"data": [_vector(t) for t in texts]}})


def _vector(text: str) -> list[float]:
    ideas = {IDEAS[w] for w in IDEAS if w in text.lower()}
    return [1.0 if n % 4 in ideas else -0.1 for n in range(1024)]


@pytest.fixture
def filled(database: PostgresStore, pool: Pool) -> Iterator[Pool]:
    yield pool
    with pool.connection() as conn:
        conn.execute("truncate signs, vectors")
        conn.execute("update meaning set ready = false")


def test_everyday_words_find_the_section(database: PostgresStore, filled: Pool) -> None:
    provider = Provider()
    assert make_vectors(filled, provider.client, 1000)[1] == 0
    hits = search(
        database, "Is being tardy a problem?", 3, SearchByMeaning(database, provider.client)
    )
    assert "vector" in hits[0].found_by
    assert (
        "late" in hits[0].found.passage.body.lower() + (hits[0].found.passage.heading or "").lower()
    )
    assert all(hit.found.act_id == ACT for hit in hits), "a repealed Act is left out"


def test_keywords_are_used_until_vectors_are_ready(database: PostgresStore, filled: Pool) -> None:
    provider = Provider()
    by_meaning = SearchByMeaning(database, provider.client)
    question = "What if I return a book late?"
    assert make_vectors(filled, provider.client, 2)[1] > 0
    assert search(database, question, 3, by_meaning) == search(database, question, 3)
    assert provider.texts == 2, "the question was not sent"
    make_vectors(filled, provider.client, 1000)
    assert "vector" in search(database, question, 3, by_meaning)[0].found_by


def test_keywords_are_used_when_the_provider_fails(database: PostgresStore, filled: Pool) -> None:
    make_vectors(filled, Provider().client, 1000)
    question = "What if I return a book late?"
    failing = SearchByMeaning(database, Provider(allowance=0).client)
    assert search(database, question, 3, failing) == search(database, question, 3)


def test_running_out_loses_nothing(database: PostgresStore, filled: Pool) -> None:
    made, missing = make_vectors(filled, Provider(allowance=0).client, 1000)
    assert made == 0 and missing > 0
    again = Provider()
    assert make_vectors(filled, again.client, 1000) == (again.texts, 0)
    idle = Provider()
    assert make_vectors(filled, idle.client, 1000) == (0, 0)
    assert idle.texts == 0


def test_only_changed_text_needs_a_new_vector(
    database: PostgresStore, filled: Pool, sample: MemoryStore
) -> None:
    make_vectors(filled, Provider().client, 1000)
    act = sample._acts[ACT]
    assert save_changed(filled, [act]) == 0
    first = act.provisions[0].model_copy(update={"heading": "Renamed"})
    changed: Act = act.model_copy(update={"provisions": (first, *act.provisions[1:])})
    save_act(filled, act)
    provider = Provider()
    assert make_vectors(filled, provider.client, 1000) == (0, 0), "loading again keeps vectors"
    assert save_changed(filled, [changed]) == 1
    make_vectors(filled, provider.client, 1000)
    assert provider.texts <= 1
    assert save_changed(filled, [act]) == 1
