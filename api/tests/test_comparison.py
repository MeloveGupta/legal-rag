import json
from pathlib import Path

import httpx
import numpy as np
import pytest

from pramaan import embeddings
from pramaan.comparison import VectorsInMemory, check_models, compare, compare_sizes, pick_acts
from pramaan.embeddings import EMBEDDING_MODELS, Cloudflare
from pramaan.evaluation import measure_search, score_search
from pramaan.law import Act
from pramaan.models import ModelUnavailable
from pramaan.questions import EvalQuestion
from pramaan.search import search
from pramaan.store import MemoryStore, Store

NEW = "sample-libraries-2024"
OLD = "sample-libraries-1951"


def _question(number: int, text: str, *needs: list[str], split: str = "tuning") -> EvalQuestion:
    return EvalQuestion.model_validate(
        {
            "id": f"q{number:04}",
            "question": text,
            "kind": "lookup" if needs else "near_miss",
            "split": split,
            "needs": needs,
            "reference_answer": "x",
        }
    )


QUESTIONS = [
    _question(1, "What happens if I return a book late?", [f"{NEW}/s5/1"]),
    _question(2, "ink on an atlas, and appeals", [f"{NEW}/s6"], [f"{NEW}/s7"]),
    _question(3, "Can aliens vote?", [f"{NEW}/s3", f"{NEW}/s1/2"]),
    _question(4, "Is theft covered?"),
]


def fake_cloudflare(requests: list[httpx.Request]) -> Cloudflare:
    """Embeds a text as which of a few words it has, and prefers texts about appeals."""

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        model = next((m for m in EMBEDDING_MODELS if request.url.path.endswith(m.name)), None)
        if model:
            words = ("late", "atlas", "appeal", "vote", "borrow")
            vectors = [[0.1, *(float(w in t.lower()) for w in words)] for t in body[model.field]]
            assert len(vectors) <= 32
            if model.field == "text":
                return httpx.Response(200, json={"result": {"data": vectors}})
            data = [{"index": i, "embedding": v} for i, v in enumerate(vectors)]
            # Out of order on purpose: the index decides.
            return httpx.Response(200, json={"result": {"data": data[::-1]}})
        response = [
            {"id": i, "score": float("appeal" in c["text"])} for i, c in enumerate(body["contexts"])
        ]
        return httpx.Response(200, json={"result": {"response": response}})

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return Cloudflare("account", "token", client)


def test_every_needed_group_counts(store: Store) -> None:
    results = {r.question.id: r for r in measure_search(store, QUESTIONS)}
    assert results["q0001"].ranks == (1,)
    assert len(results["q0002"].ranks) == 2
    assert results["q0003"].ranks == (None,)
    assert "q0004" not in results
    overall = score_search(list(results.values()))[-1]
    assert (overall.kind, overall.questions) == ("all", 3)
    assert overall.complete[12] == pytest.approx(2 / 3)


def test_meaning_finds_what_keywords_miss(store: Store, tmp_path: Path) -> None:
    acts = MemoryStore.sample()._acts.values()
    vectors = VectorsInMemory(acts, EMBEDDING_MODELS[0], fake_cloudflare([]).embed, tmp_path)
    hits = search(store, "Can I complain? (appeal)", 3, vectors)
    assert hits[0].found.passage.unit_id == f"{NEW}/s7"
    assert "vector" in hits[0].found_by
    assert all(hit.found.act_id == NEW for hit in hits)


def test_reranking_puts_the_best_first(store: Store) -> None:
    hits = search(store, "late book, borrow, appeal", 3, None, fake_cloudflare([]).rerank)
    assert hits[0].found.passage.unit_id == f"{NEW}/s7"


def test_saved_vectors_are_used_again(sample: MemoryStore, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []
    embed = fake_cloudflare(requests).embed
    for _ in range(2):
        VectorsInMemory(sample._acts.values(), EMBEDDING_MODELS[0], embed, tmp_path)
    assert len(requests) == 1
    assert np.load(next(tmp_path.glob("*.npy"))).shape[1] == 6


def test_the_report_leaves_out_the_held_out_half(store: Store, tmp_path: Path) -> None:
    requests: list[httpx.Request] = []
    questions = [*QUESTIONS, _question(5, "secret question", [f"{NEW}/s4"], split="held_out")]
    acts = list(MemoryStore.sample()._acts.values())
    report = compare(store, acts, questions, fake_cloudflare(requests), tmp_path)
    assert report.startswith("3 tuning questions over 2 Acts.")
    assert report.count("\n| ") == 2 + 2 + 3 * len(EMBEDDING_MODELS)
    assert not any(b"secret" in request.content for request in requests)


def test_needed_acts_are_always_picked(sample: MemoryStore) -> None:
    acts: list[Act] = list(sample._acts.values())
    assert [act.id for act in pick_acts(acts, QUESTIONS, 0)] == [NEW]
    assert {act.id for act in pick_acts(acts, QUESTIONS, 1000)} == {NEW, OLD}


def test_cloudflare_is_tried_again_only_when_that_can_help(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(embeddings.time, "sleep", lambda _: None)
    statuses = iter([429, 503, 200, 400])

    def handle(request: httpx.Request) -> httpx.Response:
        data = [{"index": 0, "embedding": [1.0]}]
        return httpx.Response(next(statuses), json={"data": data})

    cloudflare = Cloudflare("a", "t", httpx.Client(transport=httpx.MockTransport(handle)))
    model = EMBEDDING_MODELS[0]
    assert cloudflare.embed(model, ["text"]) == [[1.0]]
    with pytest.raises(ModelUnavailable, match="400"):
        cloudflare.embed(model, ["text"])


def test_long_lists_are_embedded_in_order() -> None:
    texts = [f"{'late' if n % 7 == 0 else 'x'} {n}" for n in range(100)]
    for model in EMBEDDING_MODELS:
        vectors = fake_cloudflare([]).embed(model, texts)
        assert [v[1] for v in vectors] == [float(n % 7 == 0) for n in range(100)]


def test_every_model_is_checked_before_the_long_run() -> None:
    assert len(check_models(fake_cloudflare([]))) == len(EMBEDDING_MODELS) + 1


def test_lengths_are_compared_for_the_chosen_model(store: Store, tmp_path: Path) -> None:
    acts = list(MemoryStore.sample()._acts.values())
    report = compare_sizes(store, acts, QUESTIONS, fake_cloudflare([]), tmp_path)
    assert report.count(" numbers") == 32
