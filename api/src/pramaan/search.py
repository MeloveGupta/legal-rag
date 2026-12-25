"""Finds the sections that a question is about."""

import re
from collections.abc import Sequence
from textwrap import shorten
from typing import NamedTuple, Protocol

from pramaan.contract import FoundBy, ProvisionRef, SearchHit, SearchResults
from pramaan.references import References, find_references
from pramaan.store import Found, Store

SNIPPET_LENGTH = 220
MOST_MATCHES = 5
FUSED = 30
"""How many sections of each list are merged and reranked."""
KEYWORD_WEIGHT = 0.0
"""How much keywords count when search by meaning works."""
RANK_OFFSET = 60
"""The usual constant for merging ranked lists. It keeps first places from deciding everything."""


class Hit(NamedTuple):
    found: Found
    found_by: tuple[FoundBy, ...]
    score: float
    """1 for a section that the question names. Others are relative to the best match."""


def _named(store: Store, references: References) -> dict[str, tuple[Found, FoundBy]]:
    """The sections named in the question, each followed by its old or new counterparts."""
    found: dict[str, tuple[Found, FoundBy]] = {}
    for unit in references.units:
        hits = store.units(unit)
        if len(hits) > MOST_MATCHES:
            # "Rule 1" of an Act with fifty sets of rules does not say which one is meant.
            continue
        for hit in hits:
            unit_id = hit.passage.unit_id
            found[unit_id] = (hit, "direct")
            for mapping in store.mappings(unit_id):
                for other in (mapping.old_id, mapping.new_id):
                    if other and not f"{other}/".startswith(f"{unit_id}/"):
                        for counterpart in store.enclosing_unit(other):
                            found.setdefault(counterpart.passage.unit_id, (counterpart, "mapping"))
    return found


class MeaningSearch(Protocol):
    def __call__(self, query: str, act_ids: Sequence[str], limit: int) -> list[Found]:
        """The sections whose meaning is closest. Chooses Acts as ``keyword_search`` does.
        Empty when it cannot search, and then keywords are used."""
        ...


class Reranker(Protocol):
    def __call__(self, query: str, texts: Sequence[str]) -> list[float]: ...


def _fuse(lists: dict[FoundBy, list[Found]], keyword_weight: float) -> list[Hit]:
    """Merges ranked lists by position, because their scores cannot be compared."""
    hits: dict[str, Hit] = {}
    for way, found in lists.items():
        for position, item in enumerate(found, 1):
            unit_id = item.passage.unit_id
            weight = keyword_weight if way == "keyword" and len(lists) > 1 else 1
            score = weight / (RANK_OFFSET + position)
            if unit_id in hits:
                earlier = hits[unit_id]
                hits[unit_id] = Hit(earlier.found, (*earlier.found_by, way), earlier.score + score)
            else:
                hits[unit_id] = Hit(item, (way,), score)
    return sorted(hits.values(), key=lambda hit: -hit.score)


def _reranked(hits: list[Hit], query: str, rerank: Reranker) -> list[Hit]:
    texts = [
        f"{h.found.act_title}, {h.found.passage.heading}\n{h.found.passage.body}" for h in hits
    ]
    scores = rerank(query, texts) if texts else []
    return sorted(
        (hit._replace(score=score) for hit, score in zip(hits, scores, strict=True)),
        key=lambda hit: -hit.score,
    )


def search(
    store: Store,
    query: str,
    limit: int,
    by_meaning: MeaningSearch | None = None,
    rerank: Reranker | None = None,
    keyword_weight: float = KEYWORD_WEIGHT,
) -> list[Hit]:
    references = find_references(query, store.acts())
    act_ids = [act.id for act in references.acts]
    depth = max(limit, FUSED) if by_meaning or rerank else limit
    lists: dict[FoundBy, list[Found]] = {}
    if by_meaning and (close := by_meaning(query, act_ids, depth)):
        lists["vector"] = close
    if keyword_weight or not lists:
        lists["keyword"] = store.keyword_search(query, act_ids, depth)
    found = _fuse(lists, keyword_weight)[:depth]
    ranked = {hit.found.passage.unit_id: hit for hit in found}

    named = _named(store, references)
    others = [hit for hit in found if hit.found.passage.unit_id not in named]
    if rerank:
        others = _reranked(others, query, rerank)
    best = others[0].score if others and others[0].score > 0 else 1.0
    return [
        *(
            # The passage that matched says more than the section's opening.
            Hit(ranked[id_].found, (way, *ranked[id_].found_by), 1.0)
            if id_ in ranked
            else Hit(item, (way,), 1.0)
            for id_, (item, way) in named.items()
        ),
        *(hit._replace(score=max(hit.score / best, 0.0)) for hit in others),
    ][:limit]


def reference_to(hit: Hit) -> ProvisionRef:
    passage = hit.found.passage
    return ProvisionRef(id=passage.unit_id, label=passage.label, heading=passage.heading)


def _snippet(body: str, query: str) -> str:
    """The part of a passage that starts at the first line sharing a word with the query."""
    stems = {word[:5].lower() for word in re.findall(r"\w{4,}", query)}
    lines = body.split("\n")
    start = next(
        (
            index
            for index, line in enumerate(lines)
            if stems & {word[:5].lower() for word in re.findall(r"\w{4,}", line)}
        ),
        0,
    )
    return shorten(" ".join(lines[start:]), SNIPPET_LENGTH, placeholder="…")


def search_results(
    store: Store, query: str, limit: int, by_meaning: MeaningSearch | None = None
) -> SearchResults:
    return SearchResults(
        query=query,
        hits=tuple(
            SearchHit(
                provision=reference_to(hit),
                act_title=hit.found.act_title,
                snippet=_snippet(hit.found.passage.body, query),
            )
            for hit in search(store, query, limit, by_meaning)
        ),
    )
