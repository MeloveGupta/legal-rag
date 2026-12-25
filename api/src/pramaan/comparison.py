"""Compares ways of searching, to choose the embedding model by test."""

import hashlib
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

import numpy as np

from pramaan.embeddings import EMBEDDING_MODELS, RERANKER, Cloudflare, EmbeddingModel
from pramaan.evaluation import DEPTHS, SearchResult, measure_search, score_search
from pramaan.law import Act, ActStatus
from pramaan.passages import passages
from pramaan.questions import EvalQuestion, Split
from pramaan.search import MeaningSearch
from pramaan.store import Found, Store

PART = 1000
CHOSEN = next(model for model in EMBEDDING_MODELS if "qwen" in model.name)


def check_models(cloudflare: Cloudflare) -> list[str]:
    """Asks every model something small, so that a problem shows before the long run starts."""
    lines = []
    for model in EMBEDDING_MODELS:
        texts = [model.for_query("Can a tenant be evicted?"), "Eviction of tenants.", "Tea duty."]
        query, near, far = np.array(cloudflare.embed(model, texts))
        closer = query @ near / np.linalg.norm(near) > query @ far / np.linalg.norm(far)
        lines.append(f"{model.name}: {len(query)} numbers, {'sensible' if closer else 'WRONG'}")
    good, bad = cloudflare.rerank("Can a tenant be evicted?", ["Eviction of tenants.", "Tea duty."])
    lines.append(f"{RERANKER}: {'sensible' if good > bad else 'WRONG'}")
    return lines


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
        embed: Callable[[EmbeddingModel, Sequence[str]], list[list[float]]],
        saved: Path,
    ) -> None:
        self._model = model
        self._embed = embed
        self._saved = saved
        self._rows = [(act, passage) for act in acts for passage in passages(act) if passage.body]
        self._vectors = self._load([model.for_passage(act.title, p) for act, p in self._rows])
        self._queries: dict[str, np.ndarray] = {}
        self.size = self._vectors.shape[1]
        """How many of each vector's first numbers to use."""
        self.shortlist: int | None = None
        """When set, this many passages are picked by the signs alone, then scored in full."""

    def _load(self, texts: list[str]) -> np.ndarray:
        """Vectors are saved a part at a time, because making them uses the free allowance. A
        run that fails halfway loses little."""
        self._saved.mkdir(parents=True, exist_ok=True)
        parts = []
        for start in range(0, len(texts), PART):
            part = texts[start : start + PART]
            key = hashlib.sha256("\0".join([self._model.name, *part]).encode()).hexdigest()[:24]
            file = self._saved / f"{key}.npy"
            if not file.exists():
                np.save(file, self._normalised(part))
            parts.append(np.load(file))
        return np.concatenate(parts)

    def _normalised(self, texts: Sequence[str]) -> np.ndarray:
        vectors = np.array(self._embed(self._model, texts), dtype=np.float32)
        return np.asarray(vectors / np.linalg.norm(vectors, axis=1, keepdims=True))

    def __call__(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        if query not in self._queries:
            self._queries[query] = self._normalised([self._model.for_query(query)])[0]
        vector = self._queries[query][: self.size]
        vectors = self._vectors[:, : self.size]
        scores = vectors @ vector / np.linalg.norm(vectors, axis=1) / np.linalg.norm(vector)
        if self.shortlist:
            allowed = np.array(
                [
                    act.id in act_ids if act_ids else act.status != ActStatus.REPEALED
                    for act, _ in self._rows
                ]
            )
            same = ((vectors > 0) == (vector > 0)).sum(axis=1) - self.size * ~allowed
            scores[np.argsort(-same, kind="stable")[self.shortlist :]] = -1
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


def _heading(tuning: Sequence[EvalQuestion], acts: Sequence[Act]) -> list[str]:
    kinds = sorted({q.kind for q in tuning})
    return [
        f"{len(tuning)} tuning questions over {len(acts)} Acts. Each number is the share of "
        "questions for which everything needed was among the first sections found.",
        "",
        "| Search | "
        + " | ".join([*(f"First {d}" for d in DEPTHS), *(f"{k}, first 6" for k in kinds)])
        + " |",
        "| --- |" + " --- |" * (len(DEPTHS) + len(kinds)),
    ]


def compare_sizes(
    store: Store,
    acts: Sequence[Act],
    questions: Sequence[EvalQuestion],
    cloudflare: Cloudflare,
    saved: Path,
) -> str:
    """How much shorter vectors, and a little help from keywords, change the chosen model."""
    tuning = [q for q in questions if q.split == Split.TUNING and not q.should_refuse]
    vectors = VectorsInMemory(acts, CHOSEN, cloudflare.embed, saved)
    lines = _heading(tuning, acts)
    for size in (1024, 768, 512, 256):
        for shortlist in (None, 200):
            for weight in (0, 0.1, 0.25, 0.5):
                vectors.size, vectors.shortlist = size, shortlist
                name = f"{size} numbers{', by signs first' if shortlist else ''}, keywords {weight}"
                found = measure_search(store, tuning, vectors, keyword_weight=weight)
                lines.append(_row(name, found))
    return "\n".join(lines) + "\n"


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
    lines = [
        *_heading(tuning, acts),
        _row("Keywords", measure_search(store, tuning)),
        _row("Keywords, reranked", measure_search(store, tuning, None, cloudflare.rerank)),
    ]
    alone: Store = _MeaningOnly(store)  # type: ignore[assignment]
    for model in EMBEDDING_MODELS:
        name = model.name.rsplit("/", 1)[-1]
        print(f"Testing {name}.", flush=True)
        by_meaning: MeaningSearch = VectorsInMemory(acts, model, cloudflare.embed, saved)
        lines += [
            _row(f"{name} alone", measure_search(alone, tuning, by_meaning)),
            _row(f"Keywords and {name}", measure_search(store, tuning, by_meaning)),
            _row(
                f"Keywords and {name}, reranked",
                measure_search(store, tuning, by_meaning, cloudflare.rerank),
            ),
        ]
    return "\n".join(lines) + "\n"
