"""Measures the pipeline on the evaluation questions."""

from collections import defaultdict
from collections.abc import Iterable

from pramaan.law import Model, ProvisionId
from pramaan.questions import EvalQuestion
from pramaan.search import KEYWORD_WEIGHT, MeaningSearch, Reranker, search
from pramaan.store import Store

DEPTHS = (1, 3, 6, 12)


class SearchResult(Model):
    """Where each group of needed provisions first appeared. None when it did not."""

    question: EvalQuestion
    ranks: tuple[int | None, ...]

    def complete_within(self, depth: int) -> bool:
        return all(rank is not None and rank <= depth for rank in self.ranks)


class SearchScore(Model):
    kind: str
    questions: int
    complete: dict[int, float]
    """For each depth, the share of questions with everything they need in the first sections."""


def is_inside(needed: ProvisionId, unit_id: ProvisionId) -> bool:
    """Whether ``needed`` is ``unit_id`` or a part of it."""
    return f"{needed}/".startswith(f"{unit_id}/")


def measure_search(
    store: Store,
    questions: Iterable[EvalQuestion],
    by_meaning: MeaningSearch | None = None,
    rerank: Reranker | None = None,
    keyword_weight: float = KEYWORD_WEIGHT,
) -> list[SearchResult]:
    """Runs search on every question that has an answer."""
    results = []
    for question in questions:
        if question.should_refuse:
            continue
        hits = search(store, question.question, max(DEPTHS), by_meaning, rerank, keyword_weight)
        found = [hit.found.passage.unit_id for hit in hits]
        results.append(
            SearchResult(
                question=question,
                ranks=tuple(
                    next(
                        (
                            rank
                            for rank, unit_id in enumerate(found, 1)
                            if any(is_inside(needed, unit_id) for needed in group)
                        ),
                        None,
                    )
                    for group in question.needs
                ),
            )
        )
    return results


def score_search(results: Iterable[SearchResult]) -> list[SearchScore]:
    """One row per kind of question, then one for all of them."""
    by_kind: dict[str, list[SearchResult]] = defaultdict(list)
    for result in results:
        by_kind[result.question.kind].append(result)
        by_kind["all"].append(result)
    kinds = sorted(by_kind, key=lambda kind: (kind == "all", kind))
    return [
        SearchScore(
            kind=kind,
            questions=len(by_kind[kind]),
            complete={
                depth: sum(r.complete_within(depth) for r in by_kind[kind]) / len(by_kind[kind])
                for depth in DEPTHS
            },
        )
        for kind in kinds
    ]
