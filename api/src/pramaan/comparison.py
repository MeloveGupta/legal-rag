"""Compares ways of searching, to choose the embedding model by test."""

import hashlib
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np

from pramaan.embeddings import EMBEDDING_MODELS, Cloudflare, EmbeddingModel
from pramaan.evaluation import DEPTHS, SearchResult, measure_search, score_search
from pramaan.law import Act, ActStatus
from pramaan.passages import passages
from pramaan.questions import EvalQuestion, Split
from pramaan.search import MeaningSearch
from pramaan.store import Found, Store


def pick_acts(acts: Iterable[Act], questions: Iterable[EvalQuestion], size: int) -> list[Act]:
    """Every Act that a question needs, then others in a fixed mixed order, up to ``size``
    passages. A smaller collection keeps the test within a day's free allowance."""
    needed = {id_.split("/")[0] for q in questions for group in q.needs for id_ in group}
    ordered = sorted(
        acts, key=lambda a: (a.id not in needed, hashlib.sha256(a.id.encode()).hexdigest())
    )
    picked, total = [], 0
    for act in ordered:
        length = sum(1 for _ in passages(act))
        if act.id in needed or total + length <= size:
            picked.append(act)
            total += length
    return picked


class VectorsInMemory:
    """Finds the closest passages by comparing with all of them. Exact, and fine for a test."""

    def __init__(
        self,
        acts: Iterable[Act],
        model: EmbeddingModel,
        embed: Callable[[str, Sequence[str]], list[list[float]]],
        saved: Path,
    ) -> None:
        self._model = model
        self._embed = embed
        self._saved = saved
        self._rows = [(act, passage) for act in acts for passage in passages(act) if passage.body]
        self._vectors = self._load([model.for_passage(act.title, p) for act, p in self._rows])
        self._queries: dict[str, np.ndarray] = {}

    def _load(self, texts: list[str]) -> np.ndarray:
        """Vectors are saved between runs, because making them uses the free allowance."""
        key = hashlib.sha256("\0".join([self._model.name, *texts]).encode()).hexdigest()[:24]
        file = self._saved / f"{key}.npy"
        if not file.exists():
            self._saved.mkdir(parents=True, exist_ok=True)
            np.save(file, self._normalised(texts))
        return np.asarray(np.load(file))

    def _normalised(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.array(self._embed(self._model.name, texts), dtype=np.float32)
        return np.asarray(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))

    def __call__(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        if query not in self._queries:
            self._queries[query] = self._normalised([self._model.for_query(query)])[0]
        scores = self._vectors @ self._queries[query]
        best: dict[str, Found] = {}
        for index in np.argsort(-scores):
            act, passage = self._rows[index]
            if act.id not in act_ids and (act_ids or act.status == ActStatus.REPEALED):
                continue
            found = Found(passage, act.id, act.title, float(scores[index]))
            best.setdefault(passage.unit_id, found)
            if len(best) == limit:
                break
        return list(best.values())


class _MeaningOnly:
    """A store whose keyword search finds nothing, to see what vectors do alone."""

    def __init__(self, store: Store) -> None:
        self._store = store

    def __getattr__(self, name: str) -> object:
        return getattr(self._store, name)

    def keyword_search(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        return []


def _row(name: str, results: list[SearchResult]) -> str:
    scores = {score.kind: score.complete for score in score_search(results)}
    shares = [scores["all"][depth] for depth in DEPTHS]
    kinds = [scores[kind][6] for kind in sorted(scores) if kind != "all"]
    return f"| {name} | " + " | ".join(f"{share:.0%}" for share in [*shares, *kinds]) + " |"


def compare(
    store: Store,
    acts: Sequence[Act],
    questions: Sequence[EvalQuestion],
    cloudflare: Cloudflare,
    saved: Path,
) -> str:
    """A Markdown table, on the tuning half only. The held-out half waits for the final test."""
    tuning = [q for q in questions if q.split == Split.TUNING and not q.should_refuse]
    kinds = sorted({q.kind for q in tuning})
    lines = [
        f"{len(tuning)} tuning questions over {len(acts)} Acts. Each number is the share of "
        "questions for which everything needed was among the first sections found.",
        "",
        "| Search | "
        + " | ".join([*(f"First {d}" for d in DEPTHS), *(f"{k}, first 6" for k in kinds)])
        + " |",
        "| --- |" + " --- |" * (len(DEPTHS) + len(kinds)),
        _row("Keywords", measure_search(store, tuning)),
        _row("Keywords, reranked", measure_search(store, tuning, None, cloudflare.rerank)),
    ]
    alone: Store = _MeaningOnly(store)  # type: ignore[assignment]
    for model in EMBEDDING_MODELS:
        by_meaning: MeaningSearch = VectorsInMemory(acts, model, cloudflare.embed, saved)
        name = model.name.rsplit("/", 1)[-1]
        lines += [
            _row(f"{name} alone", measure_search(alone, tuning, by_meaning)),
            _row(f"Keywords and {name}", measure_search(store, tuning, by_meaning)),
            _row(
                f"Keywords and {name}, reranked",
                measure_search(store, tuning, by_meaning, cloudflare.rerank),
            ),
        ]
    return "\n".join(lines) + "\n"
